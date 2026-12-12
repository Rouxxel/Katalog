import json
import tempfile
import time
from pathlib import Path

import pytest

from src.models.card_models import LibraryCardDraft
from src.resources.errors import ExtractionError
from src.resources.extractors import ExtractedSource
from src.resources.jobs import job_manager
from src.resources.pipelines import explain_pipeline, pipeline_runner, verify_pipeline
from src.utils.limiter import limiter

MB = 1024 * 1024


@pytest.fixture(autouse=True)
def environment(monkeypatch, allow_public_draft):
    limiter.reset()
    monkeypatch.setenv("NEBIUS_API_KEY", "placeholder-value")
    monkeypatch.setenv("TAVILY_API_KEY", "placeholder-value")
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        yield


@pytest.fixture(autouse=True)
def fake_pipelines(monkeypatch):
    def draft(mode, source):
        return LibraryCardDraft(
            mode=mode, source_type=source.source_type, source_label=source.label, title="T", summary="S"
        )

    async def explain(source, report_step):
        report_step("consulting_archives")
        report_step("drafting_specimen")
        return draft("explain", source)

    async def verify(source, report_step):
        for key in ("extracting_claims", "consulting_archives", "weighing_evidence"):
            report_step(key)
        return draft("verify", source)

    monkeypatch.setattr(explain_pipeline, "run", explain)
    monkeypatch.setattr(verify_pipeline, "run", verify)


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for frame in body.strip().split("\n\n"):
        lines = frame.split("\n")
        name = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((name, data))
    return events


def read_stream(client, job_id: str):
    response = client.get(f"/api/jobs/{job_id}/events")
    assert response.status_code == 200
    return response, parse_sse(response.text)


def submit_text(client, mode="explain", source_type="text", content="some text"):
    return client.post("/api/process", json={"mode": mode, "source_type": source_type, "content": content})


def test_text_explain_job_streams_steps_then_done(client):
    response = submit_text(client)

    assert response.status_code == 202
    http_response, events = read_stream(client, response.json()["job_id"])
    assert http_response.headers["content-type"].startswith("text/event-stream")
    assert http_response.headers["cache-control"] == "no-cache"
    assert http_response.headers["x-accel-buffering"] == "no"
    assert "event: step" in http_response.text
    assert "event: done" in http_response.text
    assert [name for name, _ in events] == ["step"] * 4 + ["done"]
    assert [data["key"] for name, data in events if name == "step"] == [
        "reading_source",
        "consulting_archives",
        "drafting_specimen",
        "binding_card",
    ]
    assert events[-1][1]["card"]["call_number"] == "KAT-001"


def test_verify_job_streams_five_steps_then_done(client):
    job_id = submit_text(client, mode="verify").json()["job_id"]

    _, events = read_stream(client, job_id)

    assert [name for name, _ in events] == ["step"] * 5 + ["done"]
    assert events[-2][1]["total"] == 5
    assert events[-1][1]["card"]["mode"] == "verify"


def test_voice_source_type_is_stored_on_the_card(client):
    job_id = submit_text(client, source_type="voice").json()["job_id"]

    _, events = read_stream(client, job_id)

    assert events[-1][1]["card"]["source_type"] == "voice"


def test_extraction_failure_yields_error_event_and_no_card(client, monkeypatch):
    async def fail(text):
        raise ExtractionError("Could not read that")

    monkeypatch.setattr(pipeline_runner.text_extractor, "extract", fail)
    job_id = submit_text(client).json()["job_id"]

    response, events = read_stream(client, job_id)

    assert "event: error" in response.text
    assert events[-1] == ("error", {"message": "This source could not be read."})
    assert "event: done" not in response.text


def test_pdf_upload_is_accepted_and_processed(client, monkeypatch):
    async def fake_extract(data, filename):
        return pipeline_runner.ExtractedSource(text="body", label=filename, source_type="pdf")

    monkeypatch.setattr(pipeline_runner.pdf_extractor, "extract", fake_extract)

    response = client.post(
        "/api/process-file", data={"mode": "explain"}, files={"file": ("paper.PDF", b"%PDF-1.4", "application/pdf")}
    )

    assert response.status_code == 202
    _, events = read_stream(client, response.json()["job_id"])
    assert events[-1][1]["card"]["source_label"] == "PDF document"
    assert events[-1][1]["card"]["source_type"] == "pdf"


def test_doc_upload_returns_415_and_creates_no_job(client, monkeypatch):
    created = []
    monkeypatch.setattr(job_manager, "create_job", lambda: created.append(1))

    response = client.post(
        "/api/process-file", data={"mode": "explain"}, files={"file": ("old.doc", b"data", "application/msword")}
    )

    assert response.status_code == 415
    assert created == []


def test_unknown_extension_returns_415(client):
    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": ("a.txt", b"x", "text/plain")})

    assert response.status_code == 415


def test_oversized_upload_returns_413(client):
    big = b"0" * (11 * MB)

    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": ("big.pdf", big)})

    assert response.status_code == 413


def test_empty_upload_returns_400(client):
    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": ("a.pdf", b"")})

    assert response.status_code == 400


def test_file_with_invalid_mode_returns_400(client):
    response = client.post("/api/process-file", data={"mode": "nope"}, files={"file": ("a.pdf", b"x")})

    assert response.status_code == 400


def test_invalid_mode_returns_400(client):
    assert submit_text(client, mode="summarize").status_code == 400


def test_invalid_source_type_returns_400(client):
    assert submit_text(client, source_type="pdf").status_code == 400


@pytest.mark.parametrize("content", ["", "   \n"])
def test_empty_content_returns_400(client, content):
    assert submit_text(client, content=content).status_code == 400


@pytest.mark.parametrize("missing", ["NEBIUS_API_KEY", "TAVILY_API_KEY"])
def test_missing_api_key_returns_503(client, monkeypatch, missing):
    monkeypatch.delenv(missing)

    response = submit_text(client)

    assert response.status_code == 503
    assert "detail" in response.json()


def test_missing_api_key_returns_503_for_files(client, monkeypatch):
    monkeypatch.setenv("NEBIUS_API_KEY", "  ")

    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": ("a.pdf", b"x")})

    assert response.status_code == 503


def test_unknown_job_returns_404(client):
    response = client.get("/api/jobs/does-not-exist/events")

    assert response.status_code == 404
    assert "detail" in response.json()


def test_late_subscriber_gets_replayed_events(client):
    job_id = submit_text(client).json()["job_id"]
    read_stream(client, job_id)
    time.sleep(0.01)

    _, events = read_stream(client, job_id)

    assert events[-1][0] == "done"


@pytest.fixture
def seen_notes(monkeypatch):
    """Record the note each pipeline receives (None when it is called without one)."""
    seen: list[str | None] = []

    async def capture(source, report_step, note=None):
        seen.append(note)
        return LibraryCardDraft(
            mode="explain", source_type=source.source_type, source_label=source.label, title="T", summary="S"
        )

    monkeypatch.setattr(explain_pipeline, "run", capture)
    monkeypatch.setattr(verify_pipeline, "run", capture)
    return seen


def finish(client, response):
    assert response.status_code == 202
    read_stream(client, response.json()["job_id"])


def test_note_is_trimmed_and_passed_to_the_pipeline(client, seen_notes):
    response = client.post(
        "/api/process",
        json={"mode": "explain", "source_type": "text", "content": "some text", "note": "  Why? \n"},
    )
    finish(client, response)
    assert seen_notes == ["Why?"]


@pytest.mark.parametrize("note", [None, "", "   \n "])
def test_missing_or_blank_note_is_absent(client, seen_notes, note):
    body = {"mode": "verify", "source_type": "text", "content": "some text", "note": note}
    finish(client, client.post("/api/process", json=body))
    assert seen_notes == [None]


def test_no_note_field_is_absent(client, seen_notes):
    finish(client, submit_text(client))
    assert seen_notes == [None]


def test_note_of_1000_characters_is_accepted(client, seen_notes):
    body = {"mode": "explain", "source_type": "text", "content": "some text", "note": "n" * 1000}
    finish(client, client.post("/api/process", json=body))
    assert seen_notes == ["n" * 1000]


def test_too_long_note_returns_400_and_creates_no_job(client, seen_notes):
    body = {"mode": "explain", "source_type": "text", "content": "some text", "note": "n" * 1001}
    response = client.post("/api/process", json=body)
    assert response.status_code == 400
    assert "1000" in response.json()["detail"]
    assert seen_notes == []


def test_file_note_form_field_is_trimmed_and_passed(client, monkeypatch, seen_notes):
    async def fake_extract(data, filename):
        return ExtractedSource(text="body", label=filename, source_type="pdf")

    monkeypatch.setattr(pipeline_runner.pdf_extractor, "extract", fake_extract)
    response = client.post(
        "/api/process-file",
        data={"mode": "explain", "note": "  Focus on chapter 2  "},
        files={"file": ("paper.pdf", b"%PDF-1.4", "application/pdf")},
    )
    finish(client, response)
    assert seen_notes == ["Focus on chapter 2"]


def test_file_without_note_is_absent(client, monkeypatch, seen_notes):
    async def fake_extract(data, filename):
        return ExtractedSource(text="body", label=filename, source_type="pdf")

    monkeypatch.setattr(pipeline_runner.pdf_extractor, "extract", fake_extract)
    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": ("paper.pdf", b"%PDF-1.4")})
    finish(client, response)
    assert seen_notes == [None]


def test_file_with_too_long_note_returns_400(client, seen_notes):
    response = client.post(
        "/api/process-file",
        data={"mode": "explain", "note": "n" * 1001},
        files={"file": ("paper.pdf", b"%PDF-1.4")},
    )
    assert response.status_code == 400
    assert seen_notes == []
