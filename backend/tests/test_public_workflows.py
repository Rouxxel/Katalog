"""Public library contracts across anonymous web/extension clients."""

import asyncio
import json
from threading import Event
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api_endpoints.routers.process import process_router
from src.models.card_models import LibraryCardDraft, SourceCitation
from src.resources.clients import nebius_client, tavily_client
from src.resources.db import card_repository as repo
from src.resources.db.postgres import connection_options
from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import ExtractedSource, pdf_extractor
from src.resources.jobs import job_manager
from src.resources.pipelines import explain_pipeline, library_decisions, pipeline_runner, publication
from src.utils.limiter import limiter


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "library.db"))
    monkeypatch.setenv("NEBIUS_API_KEY", "test-only")
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    limiter.reset()


def book(title, **fields):
    data = {
        "mode": "explain",
        "source_type": "text",
        "source_label": "Pasted text",
        "title": title,
        "summary": "A public explanation.",
        "tags": ["solar", "energy"],
    }
    return LibraryCardDraft(**{**data, **fields})


def terminal(client, response):
    assert response.status_code == 202
    stream = client.get(f"/api/jobs/{response.json()['job_id']}/events")
    assert stream.status_code == 200
    event, data = stream.text.strip().split("\n\n")[-1].splitlines()
    return event.removeprefix("event: "), json.loads(data.removeprefix("data: "))


def test_clear_hit_returns_same_id_without_providers(client, monkeypatch):
    card = asyncio.run(repo.insert_card(book("Solar panel shading")))
    monkeypatch.delenv("NEBIUS_API_KEY")
    classifier = AsyncMock(side_effect=AssertionError("Paid calls on a clear hit"))
    monkeypatch.setattr(nebius_client, "chat_json", classifier)
    event, data = terminal(
        client,
        client.post(
            "/api/process",
            json={"mode": "explain", "source_type": "text", "content": "Please explain solar panel shading."},
        ),
    )
    assert event == "done" and data["reused"] is True and data["card"]["id"] == card.id
    assert asyncio.run(repo.count()) == 1
    classifier.assert_not_awaited()
    assert data["card"]["research_depth"] == "standard"

    unavailable = client.post(
        "/api/process",
        json={
            "mode": "explain", "source_type": "text", "content": card.title, "research_depth": "scholarly",
        },
    )
    assert unavailable.status_code == 503
    assert "OpenAlex is not configured" in unavailable.json()["detail"]


@pytest.mark.parametrize("entry", ["json", "file", "followup"])
def test_scholarly_submission_bypasses_completed_book_reuse(client, monkeypatch, allow_public_draft, entry):
    existing = asyncio.run(repo.insert_card(book("Solar panel shading")))
    asyncio.run(repo.insert_card(book("Solar panel shading"), existing.id))
    monkeypatch.setenv("OPENALEX_API_KEY", "test-only")
    monkeypatch.delenv("TAVILY_API_KEY")
    no_reuse = AsyncMock(side_effect=AssertionError("Scholarly submissions must research independently"))
    monkeypatch.setattr(library_decisions, "known_followup", no_reuse)
    monkeypatch.setattr(library_decisions, "equivalent", no_reuse)
    monkeypatch.setattr(library_decisions, "topic", AsyncMock(return_value=("accept", "Solar panel shading")))
    monkeypatch.setattr(pdf_extractor, "extract", AsyncMock(return_value=ExtractedSource(
        text=existing.title, label="PDF", source_type="pdf",
    )))

    async def research(source, report_step, *, research_depth):
        assert research_depth == "scholarly"
        assert source.text == existing.title
        return book(existing.title, source_type=source.source_type, research_depth=research_depth)

    monkeypatch.setattr(explain_pipeline, "run", research)
    payload = {"mode": "explain", "research_depth": "scholarly"}
    if entry == "file":
        target = "/api/process-file"
        options = {"data": payload, "files": {"file": ("book.pdf", b"pdf sample", "application/pdf")}}
    elif entry == "followup":
        target = f"/api/library/{existing.id}/followups"
        options = {"json": {**payload, "question": existing.title}}
    else:
        target = "/api/process"
        options = {"json": {**payload, "source_type": "text", "content": existing.title}}
    event, data = terminal(client, client.post(target, **options))
    assert event == "done"
    assert data["reused"] is False
    assert data["card"]["id"] != existing.id
    assert data["card"]["research_depth"] == "scholarly"
    no_reuse.assert_not_awaited()
    if entry == "followup":
        assert asyncio.run(repo.is_followup(existing.id, data["card"]["id"]))


def test_depth_validation(client):
    invalid = {"mode": "explain", "research_depth": "unexpected"}
    assert client.post(
        "/api/process", json={**invalid, "source_type": "text", "content": "Solar panel shading"}
    ).status_code == 422
    assert client.post(
        "/api/process-file", data=invalid, files={"file": ("book.pdf", b"pdf sample", "application/pdf")}
    ).status_code == 422
    assert client.post(
        "/api/library/unused/followups", json={**invalid, "question": "Solar panel shading"}
    ).status_code == 422


def test_in_flight_jobs_and_idempotency_keys_are_depth_specific(client, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "test-only")
    release = Event()

    async def pending(job_id, request):
        await asyncio.to_thread(release.wait, 5)

    monkeypatch.setattr(pipeline_runner, "run", pending)
    body = {"mode": "explain", "source_type": "text", "content": "Solar panel shading"}
    retry = {"Idempotency-Key": str(uuid4())}
    try:
        standard = client.post("/api/process", json=body, headers=retry)
        scholarly_body = {**body, "research_depth": "scholarly"}
        scholarly = client.post("/api/process", json=scholarly_body, headers=retry)
        coalesced = client.post("/api/process", json=scholarly_body)
        assert standard.status_code == scholarly.status_code == coalesced.status_code == 202
        assert standard.json() != scholarly.json()
        assert coalesced.json() == scholarly.json()
    finally:
        release.set()


def test_scholarly_provider_failure_is_actionable_and_leaks_no_details(client, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "test-only")
    monkeypatch.setattr(
        explain_pipeline, "run", AsyncMock(side_effect=UpstreamError("openalex", "internal provider detail"))
    )
    response = client.post("/api/process", json={
        "mode": "explain", "source_type": "text", "content": "Solar panel shading", "research_depth": "scholarly",
    })
    event, data = terminal(client, response)
    assert event == "error"
    assert "OpenAlex" in data["message"] and "choose Standard" in data["message"]
    assert "internal provider detail" not in data["message"]
    assert asyncio.run(repo.count()) == 0


def test_public_followups_across_readers(client, monkeypatch, caplog):
    root = asyncio.run(repo.insert_card(book("How solar panels generate power")))
    question = "What happens when that roof is partly shaded?"
    focus = "Effects of partial shading on solar power output"
    personal_token = "contributor-contact"
    calls = []

    async def model(system, payload, schema_name, schema):
        calls.append((schema_name, json.loads(payload)))
        return {
            "book_topic": {"decision": "accept", "focus": focus},
            "public_release_review": {"safe": True},
            "reuse_public_output": {"id": ""},
        }[schema_name]

    async def research(source, report_step, **options):
        assert source.text == focus
        return book(
            "Partial shade and power loss",
            citations=[
                SourceCitation(
                    id=1,
                    title="Paper",
                    domain="untrusted",
                    url=f"https://example.org/paper?utm_source={personal_token}#fragment",
                    snippet="Panel shading affects output.",
                )
            ],
        )

    monkeypatch.setattr(nebius_client, "chat_json", model)
    monkeypatch.setattr(explain_pipeline, "run", research)
    path = f"/api/library/{root.id}/followups"
    first = terminal(client, client.post(path, json={"mode": "explain", "question": question}))[1]
    assert first["reused"] is False
    output = first["card"]
    assert output["citations"][0]["url"] == "https://example.org/paper"
    assert output["citations"][0]["domain"] == "example.org"
    assert [p["root"]["title"] for name, p in calls if name == "book_topic"] == [root.title]
    with TestClient(client.app) as reader:
        assert reader.get(path + "?limit=1").json() == [output]
        assert reader.get(path + "?limit=1&offset=1").json() == []
        assert reader.get("/api/library/" + output["id"]).json()["card"] == output
        reuse = terminal(reader, reader.post(path, json={"mode": "explain", "question": output["title"]}))[1]
        assert reuse == {"card": output, "reused": True}
    assert len([name for name, _ in calls if name == "book_topic"]) == 1
    saved = json.dumps([c.model_dump() for c in asyncio.run(repo.list_cards())])
    for private in (question, personal_token):
        assert private not in saved and private not in caplog.text
    assert asyncio.run(repo.count()) == 2


@pytest.mark.parametrize(
    ("question", "decision"),
    [("How should I trade those stocks?", "new_book"), ("What about that other thing?", "clarify")],
)
def test_drift_creates_no_job_or_link(client, monkeypatch, question, decision):
    parent = asyncio.run(repo.insert_card(book("Solar installation")))
    selected = asyncio.run(repo.insert_card(book("Solar energy companies"), parent.id))
    classify = AsyncMock(return_value={"decision": decision, "focus": ""})
    never = AsyncMock(side_effect=AssertionError("Research must not start"))
    monkeypatch.setattr(nebius_client, "chat_json", classify)
    monkeypatch.setattr(explain_pipeline, "run", never)
    monkeypatch.setattr(job_manager, "create_job", lambda: pytest.fail("Unexpected job"))
    path = f"/api/library/{parent.id}/followups"
    response = client.post(path, json={"mode": "verify", "question": question, "context_card_id": selected.id})
    assert response.status_code == 200 and response.json() == {"decision": decision}
    payload = json.loads(classify.await_args.args[1])
    assert payload["root"]["title"] == parent.title and payload["selected"]["title"] == selected.title
    assert asyncio.run(repo.list_followups(parent.id)) == [selected]
    never.assert_not_awaited()
    assert (
        client.post(path, json={"mode": "explain", "question": question, "context_card_id": parent.id}).status_code
        == 400
    )


@pytest.mark.parametrize("private", ["reader@example.org", "My name is Marisol Example", "(212) 555-0186"])
def test_personal_submissions_leave_no_job_or_public_record(client, monkeypatch, caplog, private):
    monkeypatch.setattr(job_manager, "create_job", lambda: pytest.fail("Unexpected job"))
    response = client.post("/api/process", json={"mode": "explain", "source_type": "text", "content": private})
    assert response.status_code == 400 and private not in response.text
    assert private not in caplog.text and asyncio.run(repo.count()) == 0


@pytest.mark.parametrize("mode", ["explain", "verify"])
def test_mixed_evidence_publishes_only_eligible_citations(client, monkeypatch, mode):
    question = "Why does table salt dissolve in water?"
    claim = "Table salt never dissolves in water."
    safe_url = "https://example.org/chemistry"
    reddit_url = "https://www.reddit.com/r/chemistry/comments/abc123/ions_in_water/"
    unsafe_url = "https://example.org/archive?document=chemistry"
    unsafe_snippet = "Contact reader@example.org for the worksheet."
    search = AsyncMock(
        return_value=[
            {"url": unsafe_url, "title": "Archive"},
            {"url": safe_url, "title": "Worksheet", "snippet": unsafe_snippet},
            {
                "url": safe_url,
                "title": "Chemistry by Jordan Example",
                "snippet": "Water surrounds sodium and chloride ions.",
            },
            {"url": reddit_url, "title": "Ions in water by u/LabNotesExample", "snippet": "Discussion of ions."},
        ]
    )
    answer = {
        "title": "Dissolving table salt",
        "tags": ["chemistry", "water"],
        "summary": "Water separates sodium and chloride ions [1].",
    }
    responses = {
        "explain_topic": {"topic": "Dissolving table salt", "search_queries": ["salt in water"]},
        "verify_claims": {"claims": [claim]},
        "explain_synthesis": answer,
        "verify_judgment": {
            **answer,
            "verification_report": {
                "overall_verdict": "MISLEADING",
                "confidence_note": "The source directly addresses the claim.",
                "missing_context": "None.",
                "claims": [{"claim": claim, "verdict": "MISLEADING", "explanation": "See [1].", "citation_ids": [1]}],
            },
        },
        "public_release_review": {"safe": True},
    }
    model = AsyncMock(side_effect=lambda system, payload, schema_name, schema: responses[schema_name])
    monkeypatch.setattr(nebius_client, "chat_json", model)
    monkeypatch.setattr(tavily_client, "search", search)

    event, data = terminal(
        client,
        client.post("/api/process", json={"mode": mode, "source_type": "text", "content": question}),
    )

    assert event == "done", data
    card = data["card"]
    assert [(c["id"], c["url"], c["title"]) for c in card["citations"]] == [
        (1, safe_url, "Chemistry by Jordan Example"),
        (2, reddit_url, "Ions in water by u/LabNotesExample"),
    ]
    prompt = next(
        call.args[1] for call in model.await_args_list if call.args[2] in {"explain_synthesis", "verify_judgment"}
    )
    assert "[1] Chemistry by Jordan Example" in prompt
    assert "[2] Ions in water by u/LabNotesExample" in prompt and "[3]" not in prompt
    assert unsafe_url not in prompt and unsafe_snippet not in prompt
    review = next(call.args for call in model.await_args_list if call.args[2] == "public_release_review")
    assert "public author names and account handles" in review[0]
    assert json.loads(review[1])["public_output"]["citations"] == card["citations"]
    if mode == "verify":
        report = card["verification_report"]
        assert report["overall_verdict"] == "MISLEADING"
        assert report["claims"][0]["citation_ids"] == [1]
        reviewed_report = json.loads(review[1])["public_output"]["verification_report"]
        assert "overall_verdict" not in reviewed_report
        assert "verdict" not in reviewed_report["claims"][0]
        assert reviewed_report["claims"][0]["claim"] == claim
        assert reviewed_report["claims"][0]["explanation"] == "See [1]."
    assert [saved.id for saved in asyncio.run(repo.list_cards())] == [card["id"]]


@pytest.mark.parametrize(
    ("safe", "private_title", "reason"),
    [
        (True, "Worksheet from reader@example.org", "unsafe_output"),
        (False, "Marisol Example's private file", "review_rejected"),
        (None, "Marisol Example's private file", "review_invalid"),
        ("true", "Marisol Example's private file", "review_invalid"),
    ],
)
def test_private_drafts_fail_closed_before_publication(client, monkeypatch, caplog, safe, private_title, reason):
    content = "Explain shading"
    url = "https://example.org/shading"
    draft = book(private_title, citations=[SourceCitation(id=1, title="Shading", url=url, domain="", snippet="")])

    async def research(source, report_step):
        report_step("drafting_specimen")
        return draft

    reviewer = AsyncMock(return_value={"safe": safe})
    monkeypatch.setattr(nebius_client, "chat_json", reviewer)
    monkeypatch.setattr(explain_pipeline, "run", research)
    response = client.post("/api/process", json={"mode": "explain", "source_type": "text", "content": content})
    event, data = terminal(client, response)
    assert event == "error" and data["message"] == publication.PRIVACY_MESSAGE
    assert asyncio.run(repo.count()) == 0
    assert "job_publication_refused" in caplog.text
    assert f"job_id={response.json()['job_id']}" in caplog.text
    assert f"step=drafting_specimen reason={reason}" in caplog.text
    assert all(value not in caplog.text for value in (content, private_title, url))
    if reason == "unsafe_output":
        reviewer.assert_not_awaited()
    else:
        reviewer.assert_awaited_once()


@pytest.mark.parametrize(
    "url",
    [
        "https://reader:secret@example.org/private",
        "https://127.0.0.1/a",
        "https://example.org/a?token=private",
        "file:///private.pdf",
    ],
)
def test_unsafe_references_withheld(url):
    with pytest.raises(publication.PublicationRefused):
        publication.public_url(url)


async def test_in_flight_identical_submissions_share_job(monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()

    async def pending(job_id, request):
        started.set()
        await release.wait()

    monkeypatch.setattr(pipeline_runner, "run", pending)
    request = pipeline_runner.ProcessRequest(mode="explain", source_type="text", content="solar arrays")
    one = process_router._start_job(request)
    await started.wait()
    assert process_router._start_job(request) == one
    release.set()
    await asyncio.gather(*process_router._background_tasks)
    assert not process_router._active_jobs


def test_extraction_errors_hide_filename_and_private_input(client, monkeypatch, caplog):
    marker = "Synthetic-Private-Reader.pdf"
    monkeypatch.setattr(pipeline_runner.pdf_extractor, "extract", AsyncMock(side_effect=ExtractionError(marker)))
    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": (marker, b"%PDF")})
    event, data = terminal(client, response)
    assert event == "error" and marker not in data["message"] and marker not in caplog.text
    invalid = client.post("/api/process", json={"mode": [marker]})
    assert invalid.status_code == 422 and marker not in invalid.text
    assert asyncio.run(repo.count()) == 0


def test_connection_errors_hide_synthetic_credentials():
    secret = "synthetic-private-marker"
    with pytest.raises(ValueError) as error:
        connection_options(f"invalid-option-{secret}=value")
    assert secret not in str(error.value)


async def test_reuse_near_misses_and_freshness(monkeypatch):
    await repo.insert_card(book("Solar power produced in 2020", summary="Solar power generation measurements."))
    classifier = AsyncMock(return_value={"id": ""})
    monkeypatch.setattr(nebius_client, "chat_json", classifier)
    for request in ("Solar power produced in 2021", "Solar power not produced in 2020", "Latest solar power"):
        assert await library_decisions.equivalent(request, "explain") is None
    classifier.assert_not_awaited()
    assert await library_decisions.equivalent("Solar power produced in 2020", "verify") is None


def test_random_retry_key_replays_completed_job_without_regeneration(client, monkeypatch, allow_public_draft):
    from uuid import uuid4

    research = AsyncMock(return_value=book("Panel angles"))
    monkeypatch.setattr(explain_pipeline, "run", research)
    headers = {"Idempotency-Key": str(uuid4())}
    body = {"mode": "explain", "content": "Why is tilt important?", "source_type": "text"}
    first = client.post("/api/process", json=body, headers=headers)
    event, _ = terminal(client, first)
    second = client.post("/api/process", json=body, headers=headers)
    assert event == "done" and first.json() == second.json()
    research.assert_awaited_once()
    assert client.post("/api/process", json=body, headers={"Idempotency-Key": "reader@example.org"}).status_code == 400


async def test_raw_reader_question_is_withheld_even_before_model_review(monkeypatch):
    question = "How can that method explain my results?"
    reviewer = AsyncMock()
    monkeypatch.setattr(nebius_client, "chat_json", reviewer)
    with pytest.raises(publication.PublicationRefused):
        await publication.review_publication(book(question), "research topic", question)
    reviewer.assert_not_awaited()


def test_legacy_preview_and_publication_share_the_same_privacy_filter():
    from scripts.migrate import public_legacy_book
    from src.models.card_models import LibraryCard

    draft = book("Opted-in result", source_type="pdf", source_label="Marisol-private.pdf")
    saved = LibraryCard(**draft.model_dump(), id="a", call_number="KAT-100", created_at="2026-01-01T00:00:00+00:00")
    assert public_legacy_book(saved).source_label == "PDF document"
    with pytest.raises(publication.PublicationRefused):
        public_legacy_book(saved.model_copy(update={"summary":"reader@example.org"}))
