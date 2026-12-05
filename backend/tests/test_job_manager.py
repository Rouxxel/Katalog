import asyncio

import pytest

from src.resources.jobs import job_manager
from src.resources.jobs.job_manager import JobManager, format_sse


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def collect(manager: JobManager, job_id: str) -> list[tuple[str, object]]:
    return [item async for item in manager.subscribe(job_id)]


async def test_late_subscriber_replays_events_in_order():
    manager = JobManager()
    job_id = manager.create_job()
    manager.publish(job_id, "step", {"index": 1})
    manager.publish(job_id, "step", {"index": 2})
    manager.publish(job_id, "done", {"card": {}})

    events = await collect(manager, job_id)

    assert events == [("step", {"index": 1}), ("step", {"index": 2}), ("done", {"card": {}})]


async def test_subscriber_receives_events_published_while_waiting():
    manager = JobManager()
    job_id = manager.create_job()
    manager.publish(job_id, "step", {"index": 1})
    task = asyncio.create_task(collect(manager, job_id))
    await asyncio.sleep(0)
    manager.publish(job_id, "step", {"index": 2})
    await asyncio.sleep(0)
    manager.publish(job_id, "done", {"card": {}})

    events = await asyncio.wait_for(task, timeout=1)

    assert [name for name, _ in events] == ["step", "step", "done"]


async def test_two_subscribers_each_get_every_event():
    manager = JobManager()
    job_id = manager.create_job()
    first = asyncio.create_task(collect(manager, job_id))
    second = asyncio.create_task(collect(manager, job_id))
    await asyncio.sleep(0)
    manager.publish(job_id, "step", {"index": 1})
    manager.publish(job_id, "done", {})

    results = await asyncio.wait_for(asyncio.gather(first, second), timeout=1)

    assert results[0] == results[1] == [("step", {"index": 1}), ("done", {})]


async def test_iterator_terminates_after_done_and_ignores_later_events():
    manager = JobManager()
    job_id = manager.create_job()
    manager.publish(job_id, "done", {"card": {}})
    manager.publish(job_id, "step", {"index": 9})

    events = await asyncio.wait_for(collect(manager, job_id), timeout=1)

    assert events == [("done", {"card": {}})]


async def test_iterator_terminates_after_error():
    manager = JobManager()
    job_id = manager.create_job()
    manager.publish(job_id, "step", {"index": 1})
    manager.publish(job_id, "error", {"message": "boom"})

    events = await asyncio.wait_for(collect(manager, job_id), timeout=1)

    assert events == [("step", {"index": 1}), ("error", {"message": "boom"})]


def test_unknown_id_does_not_exist():
    manager = JobManager()

    assert manager.exists("missing") is False
    assert manager.exists(manager.create_job()) is True


async def test_unknown_id_raises_on_publish_and_subscribe():
    manager = JobManager()

    with pytest.raises(KeyError):
        manager.publish("missing", "step", {})
    with pytest.raises(KeyError):
        await collect(manager, "missing")


def test_expired_job_is_removed_on_next_create_job():
    clock = FakeClock()
    manager = JobManager(clock=clock)
    old_id = manager.create_job()
    clock.now += 14 * 60
    assert manager.exists(old_id) is True

    clock.now += 60
    new_id = manager.create_job()

    assert old_id not in manager._jobs
    assert manager.exists(old_id) is False
    assert manager.exists(new_id) is True


def test_expired_job_does_not_exist_even_without_cleanup():
    clock = FakeClock()
    manager = JobManager(clock=clock)
    job_id = manager.create_job()

    clock.now += 15 * 60

    assert manager.exists(job_id) is False


def test_format_sse_exact_output():
    expected = 'event: step\ndata: {"index": 1, "label": "Reading"}\n\n'
    assert format_sse("step", {"index": 1, "label": "Reading"}) == expected
    assert format_sse("error", {"message": "Ã©"}) == 'event: error\ndata: {"message": "Ã©"}\n\n'


async def test_module_level_functions_use_shared_manager():
    job_id = job_manager.create_job()
    job_manager.publish(job_id, "done", {"card": {}})

    assert job_manager.exists(job_id) is True
    assert [item async for item in job_manager.subscribe(job_id)] == [("done", {"card": {}})]
