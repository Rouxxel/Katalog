"""In-memory job manager.

Each job keeps the ordered list of events published to it. A subscriber that connects late first
replays the stored events and then waits for new ones. The stream ends after the first ``done`` or
``error`` event. Jobs expire 15 minutes after creation; expired jobs are removed whenever a new job
is created.
"""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

JOB_TTL_SECONDS = 15 * 60
TERMINAL_EVENTS = frozenset({"done", "error"})


@dataclass
class _Job:
    created_at: float
    events: list[tuple[str, Any]] = field(default_factory=list)
    finished: bool = False
    waiters: list[asyncio.Future[None]] = field(default_factory=list)


def format_sse(event_name: str, data: Any) -> str:
    """Return one Server-Sent Event frame: ``event: <name>\\ndata: <json>\\n\\n``."""
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class JobManager:
    """Stores jobs and their events. ``clock`` returns seconds and can be replaced in tests."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, ttl_seconds: float = JOB_TTL_SECONDS) -> None:
        self._clock = clock
        self._ttl = ttl_seconds
        self._jobs: dict[str, _Job] = {}

    def _is_expired(self, job: _Job) -> bool:
        return self._clock() - job.created_at >= self._ttl

    def _cleanup(self) -> None:
        for job_id in [job_id for job_id, job in self._jobs.items() if self._is_expired(job)]:
            del self._jobs[job_id]

    def create_job(self) -> str:
        """Create a job, drop expired ones, and return the new job id."""
        self._cleanup()
        job_id = uuid.uuid4().hex
        self._jobs[job_id] = _Job(created_at=self._clock())
        return job_id

    def exists(self, job_id: str) -> bool:
        """Return True when the job is known and has not expired."""
        job = self._jobs.get(job_id)
        if job is None:
            return False
        if self._is_expired(job):
            del self._jobs[job_id]
            return False
        return True

    def publish(self, job_id: str, event_name: str, data: Any) -> None:
        """Append an event to the job and wake its subscribers.

        Events published after a ``done`` or ``error`` event are ignored. Raises ``KeyError`` for an
        unknown or expired job.
        """
        if not self.exists(job_id):
            raise KeyError(job_id)
        job = self._jobs[job_id]
        if job.finished:
            return
        job.events.append((event_name, data))
        if event_name in TERMINAL_EVENTS:
            job.finished = True
        waiters, job.waiters = job.waiters, []
        for waiter in waiters:
            if not waiter.done():
                waiter.set_result(None)

    async def subscribe(self, job_id: str) -> AsyncIterator[tuple[str, Any]]:
        """Yield ``(event_name, data)`` from the first event, ending after ``done`` or ``error``.

        Raises ``KeyError`` for an unknown or expired job.
        """
        if not self.exists(job_id):
            raise KeyError(job_id)
        job = self._jobs[job_id]
        index = 0
        while True:
            while index < len(job.events):
                event_name, data = job.events[index]
                index += 1
                yield event_name, data
                if event_name in TERMINAL_EVENTS:
                    return
            waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            job.waiters.append(waiter)
            try:
                await waiter
            finally:
                if waiter in job.waiters:
                    job.waiters.remove(waiter)

_default_manager = JobManager()


def create_job() -> str:
    return _default_manager.create_job()


def exists(job_id: str) -> bool:
    return _default_manager.exists(job_id)


def publish(job_id: str, event_name: str, data: Any) -> None:
    _default_manager.publish(job_id, event_name, data)


def subscribe(job_id: str) -> AsyncIterator[tuple[str, Any]]:
    return _default_manager.subscribe(job_id)
