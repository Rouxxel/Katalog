import tempfile
from pathlib import Path

import pytest

from src.models.card_models import LibraryCardDraft
from src.resources.db import card_repository
from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.jobs import job_manager
from src.resources.pipelines import explain_pipeline, pipeline_runner, verify_pipeline
from src.resources.pipelines.pipeline_runner import ProcessRequest


@pytest.fixture(autouse=True)
def database(monkeypatch):
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        yield


def draft_for(mode: str, source: ExtractedSource) -> LibraryCardDraft:
    return LibraryCardDraft(
        mode=mode, source_type=source.source_type, source_label=source.label, title="Title", summary="Summary"
    )


@pytest.fixture
def fake_pipelines(monkeypatch):
    seen: dict[str, ExtractedSource] = {}

    async def explain(source, report_step):
        seen["explain"] = source
        report_step("consulting_archives")
        report_step("drafting_specimen")
        return draft_for("explain", source)

    async def verify(source, report_step):
        seen["verify"] = source
        for key in ("extracting_claims", "consulting_archives", "weighing_evidence"):
            report_step(key)
        return draft_for("verify", source)

    monkeypatch.setattr(explain_pipeline, "run", explain)
    monkeypatch.setattr(verify_pipeline, "run", verify)
    return seen


async def run_job(request: ProcessRequest) -> list[tuple[str, object]]:
    job_id = job_manager.create_job()
    await pipeline_runner.run(job_id, request)
    return [event async for event in job_manager.subscribe(job_id)]


def step_keys(events) -> list[str]:
    return [data["key"] for name, data in events if name == "step"]


async def test_explain_text_emits_steps_then_done_with_stored_card(fake_pipelines):
    events = await run_job(ProcessRequest(mode="explain", source_type="text", content="photosynthesis"))

    assert [name for name, _ in events] == ["step"] * 4 + ["done"]
    assert step_keys(events) == ["reading_source", "consulting_archives", "drafting_specimen", "binding_card"]
    assert [data["index"] for name, data in events if name == "step"] == [1, 2, 3, 4]
    assert {data["total"] for name, data in events if name == "step"} == {4}
    assert all(data["label"] for name, data in events if name == "step")
    card = events[-1][1]["card"]
    assert card["call_number"] == "KAT-001"
    assert card["mode"] == "explain"
    assert card["source_type"] == "text"
    assert await card_repository.count() == 1


async def test_verify_emits_five_steps_then_done(fake_pipelines):
    events = await run_job(ProcessRequest(mode="verify", source_type="text", content="claim"))

    assert step_keys(events) == [
        "reading_source",
        "extracting_claims",
        "consulting_archives",
        "weighing_evidence",
        "binding_card",
    ]
    assert {data["total"] for name, data in events if name == "step"} == {5}
    assert events[-1][0] == "done"
    assert events[-1][1]["card"]["mode"] == "verify"


async def test_voice_source_type_is_kept_on_the_card(fake_pipelines):
    events = await run_job(ProcessRequest(mode="explain", source_type="voice", content="spoken question"))

    assert fake_pipelines["explain"].source_type == "voice"
    assert events[-1][1]["card"]["source_type"] == "voice"


async def test_url_source_uses_url_extractor(fake_pipelines, monkeypatch):
    async def fake_extract(url):
        return ExtractedSource(text="page text", label="Page", source_type="url")

    monkeypatch.setattr(pipeline_runner.url_extractor, "extract", fake_extract)

    events = await run_job(ProcessRequest(mode="explain", source_type="url", content="https://example.org/a"))

    assert events[-1][1]["card"]["source_label"] == "Page"
    assert events[-1][1]["card"]["source_type"] == "url"


@pytest.mark.parametrize(("source_type", "extractor"), [("pdf", "pdf_extractor"), ("docx", "docx_extractor")])
async def test_file_sources_use_matching_extractor(fake_pipelines, monkeypatch, source_type, extractor):
    calls = []

    async def fake_extract(data, filename):
        calls.append((data, filename))
        return ExtractedSource(text="body", label=filename, source_type=source_type)

    monkeypatch.setattr(getattr(pipeline_runner, extractor), "extract", fake_extract)

    events = await run_job(ProcessRequest(mode="explain", source_type=source_type, data=b"bytes", filename="f.x"))

    assert calls == [(b"bytes", "f.x")]
    assert events[-1][1]["card"]["source_type"] == source_type


async def test_youtube_invalid_link_becomes_error_event(fake_pipelines):
    events = await run_job(ProcessRequest(mode="explain", source_type="youtube", content="https://youtu.be/x"))

    assert events[-1][0] == "error"
    assert "valid YouTube" in events[-1][1]["message"]
    assert await card_repository.count() == 0


async def test_extraction_failure_emits_error_and_stores_no_card(fake_pipelines, monkeypatch):
    async def fail(text):
        raise ExtractionError("The pasted text is empty")

    monkeypatch.setattr(pipeline_runner.text_extractor, "extract", fail)

    events = await run_job(ProcessRequest(mode="explain", source_type="text", content="x"))

    assert [name for name, _ in events] == ["step", "error"]
    assert events[-1][1] == {"message": "The pasted text is empty"}
    assert await card_repository.count() == 0


async def test_upstream_failure_emits_readable_error(fake_pipelines, monkeypatch):
    async def fail(source, report_step):
        raise UpstreamError("tavily", "No sources found")

    monkeypatch.setattr(explain_pipeline, "run", fail)

    events = await run_job(ProcessRequest(mode="explain", source_type="text", content="x"))

    assert events[-1][0] == "error"
    assert "tavily" in events[-1][1]["message"]
    assert "No sources found" in events[-1][1]["message"]
    assert await card_repository.count() == 0


async def test_unexpected_failure_is_generic_and_does_not_log_content(fake_pipelines, monkeypatch, caplog):
    async def boom(source, report_step):
        raise RuntimeError("secret user content")

    monkeypatch.setattr(explain_pipeline, "run", boom)

    with caplog.at_level("DEBUG"):
        events = await run_job(ProcessRequest(mode="explain", source_type="text", content="secret user content"))

    assert events[-1] == ("error", {"message": pipeline_runner.GENERIC_ERROR})
    assert "secret user content" not in caplog.text
    assert await card_repository.count() == 0
