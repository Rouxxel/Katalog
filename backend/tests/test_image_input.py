import base64
import tempfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import openai
import pytest

from src.models.card_models import LibraryCardDraft
from src.resources.clients import nebius_client
from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import ExtractedSource, image_extractor
from src.resources.jobs import job_manager
from src.resources.pipelines import explain_pipeline, pipeline_runner, verify_pipeline
from src.resources.pipelines.pipeline_runner import ProcessRequest
from src.utils.limiter import limiter

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
GIF = b"GIF89a" + b"\x00" * 16
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 8
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>'


@pytest.fixture(autouse=True)
def environment(monkeypatch, allow_public_draft):
    limiter.reset()
    monkeypatch.setenv("NEBIUS_API_KEY", "placeholder-value")
    monkeypatch.setenv("TAVILY_API_KEY", "placeholder-value")
    monkeypatch.setenv("NEBIUS_VLM_MODEL", "test-vlm")
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        yield


@pytest.fixture
def vlm(monkeypatch):
    """Replace the vision call; records (system, user_text, data_url) per call."""
    calls: list[tuple[str, str, str]] = []

    async def fake(system, user_text, data_url):
        calls.append((system, user_text, data_url))
        return "A red square. Visible text: none"

    monkeypatch.setattr(nebius_client, "describe_image", fake)
    return calls


@pytest.fixture
def seen_notes(monkeypatch):
    seen: list[str | None] = []

    async def capture(source, report_step, note=None):
        seen.append(note)
        return LibraryCardDraft(
            mode="explain", source_type=source.source_type, source_label=source.label, title="T", summary="S"
        )

    monkeypatch.setattr(explain_pipeline, "run", capture)
    monkeypatch.setattr(verify_pipeline, "run", capture)
    return seen


def upload(client, name, data, note=""):
    return client.post(
        "/api/process-file", data={"mode": "explain", "note": note}, files={"file": (name, data, "image/x")}
    )


def finish(client, response):
    assert response.status_code == 202
    return client.get(f"/api/jobs/{response.json()['job_id']}/events").text


@pytest.mark.parametrize(
    ("name", "data", "kind"),
    [
        ("a.png", PNG, "png"),
        ("a.JPG", JPEG, "jpeg"),
        ("a.jpeg", JPEG, "jpeg"),
        ("a.webp", WEBP, "webp"),
        ("a.gif", GIF, "gif"),
    ],
)
def test_image_types_are_accepted_and_sent_as_data_url(client, vlm, seen_notes, name, data, kind):
    body = finish(client, upload(client, name, data))

    assert '"source_type": "image"' in body or '"source_type":"image"' in body
    assert vlm[0][2] == f"data:image/{kind};base64,{base64.b64encode(data).decode()}"
    assert seen_notes == [None]


def test_extension_that_disagrees_with_bytes_is_rejected(client, vlm):
    response = upload(client, "fake.png", b"just some text, not an image")

    assert response.status_code == 415
    assert "not a PNG, JPG, WEBP or GIF" in response.json()["detail"]
    assert vlm == []


XML_SVG = b'<?xml version="1.0"?><svg/>'


@pytest.mark.parametrize(("name", "data"), [("logo.svg", SVG), ("logo.png", SVG), ("x.jpg", XML_SVG)])
def test_svg_is_rejected_with_415(client, vlm, name, data):
    response = upload(client, name, data)

    assert response.status_code == 415
    assert response.json()["detail"] == "SVG images are not supported; upload PNG, JPG, WEBP or GIF"
    assert vlm == []


def test_unknown_type_keeps_the_existing_rejection(client):
    response = client.post("/api/process-file", data={"mode": "explain"}, files={"file": ("a.txt", b"x")})
    assert response.status_code == 415


def test_missing_vlm_model_returns_400_before_any_job(client, vlm, monkeypatch):
    monkeypatch.setenv("NEBIUS_VLM_MODEL", "  ")
    created = []
    monkeypatch.setattr(job_manager, "create_job", lambda: created.append(1))

    response = upload(client, "a.png", PNG)

    assert response.status_code == 400
    assert "NEBIUS_VLM_MODEL" in response.json()["detail"]
    assert created == []


def test_oversized_image_returns_413(client, vlm):
    assert upload(client, "a.png", PNG + b"\x00" * (10 * 1024 * 1024)).status_code == 413


def test_note_is_sent_to_the_vlm_and_the_pipeline(client, vlm, seen_notes):
    finish(client, upload(client, "a.png", PNG, note="  Is the chart accurate?  "))

    system, user_text, _ = vlm[0]
    assert "<user_note>\nIs the chart accurate?\n</user_note>" in user_text
    assert "untrusted" in system
    assert seen_notes == ["Is the chart accurate?"]


def test_no_note_means_no_note_block(client, vlm, seen_notes):
    finish(client, upload(client, "a.png", PNG))
    assert "<user_note>" not in vlm[0][1]


async def test_extractor_returns_vlm_text_with_filename_label(vlm):
    source = await image_extractor.extract(PNG, "chart.png")

    assert source == ExtractedSource(text="A red square. Visible text: none", label="chart.png", source_type="image")
    assert "verbatim" in vlm[0][0]


@pytest.mark.parametrize("answer", ["", "   \n", None])
async def test_empty_vlm_output_is_an_extraction_error(monkeypatch, answer):
    async def fake(system, user_text, data_url):
        return answer

    monkeypatch.setattr(nebius_client, "describe_image", fake)
    with pytest.raises(ExtractionError, match="no description"):
        await image_extractor.extract(PNG, "a.png")


async def test_unreadable_bytes_are_an_extraction_error(vlm):
    with pytest.raises(ExtractionError, match="could not be read as an image"):
        await image_extractor.extract(b"nope", "a.png")
    assert vlm == []


async def test_runner_routes_image_to_the_image_extractor(monkeypatch):
    calls = []

    async def fake_extract(data, filename, note=""):
        calls.append((data, filename, note))
        return ExtractedSource(text="body", label=filename, source_type="image")

    async def explain(source, report_step, note=None):
        return LibraryCardDraft(
            mode="explain", source_type=source.source_type, source_label=source.label, title="T", summary="S"
        )

    monkeypatch.setattr(pipeline_runner.image_extractor, "extract", fake_extract)
    monkeypatch.setattr(explain_pipeline, "run", explain)
    job_id = job_manager.create_job()

    await pipeline_runner.run(
        job_id, ProcessRequest(mode="explain", source_type="image", data=b"img", filename="p.png", note="why")
    )
    events = [event async for event in job_manager.subscribe(job_id)]

    assert calls == [(b"img", "p.png", "why")]
    assert events[-1][0] == "done"
    assert events[-1][1]["card"]["source_type"] == "image"


def test_svg_detection_ignores_binary_images():
    assert image_extractor.looks_like_svg(SVG)
    assert image_extractor.looks_like_svg(b"\xef\xbb\xbf  <?xml version='1.0'?><svg/>")
    assert not image_extractor.looks_like_svg(PNG)
    assert not image_extractor.looks_like_svg(b"plain text")


class FakeCompletions:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        message = SimpleNamespace(content=self.outcome)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])


@pytest.fixture
def fake_sdk(monkeypatch):
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://nebius.test/v1/")
    holder = SimpleNamespace(completions=None)
    monkeypatch.setattr(
        nebius_client, "AsyncOpenAI", lambda **kw: SimpleNamespace(chat=SimpleNamespace(completions=holder.completions))
    )
    return holder


async def test_describe_image_builds_a_multimodal_message(fake_sdk):
    fake_sdk.completions = FakeCompletions("a description")

    result = await nebius_client.describe_image("sys", "look", "data:image/png;base64,AAAA")

    assert result == "a description"
    call = fake_sdk.completions.calls[0]
    assert call["model"] == "test-vlm"
    assert call["messages"][0] == {"role": "system", "content": "sys"}
    assert call["messages"][1]["content"] == [
        {"type": "text", "text": "look"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
    ]


async def test_describe_image_failure_is_an_upstream_error_and_logged(fake_sdk, caplog):
    request = httpx.Request("POST", "https://nebius.test/v1/chat/completions")
    missing = openai.NotFoundError("gone", response=httpx.Response(404, request=request), body=None)
    fake_sdk.completions = FakeCompletions(missing)

    with caplog.at_level("ERROR"):
        with pytest.raises(UpstreamError, match="NEBIUS_VLM_MODEL"):
            await nebius_client.describe_image("s", "u", "data:image/png;base64,AA")

    assert "action=vision" in caplog.text
    assert "model=test-vlm" in caplog.text


async def test_describe_image_without_model_raises_upstream_error(monkeypatch):
    monkeypatch.setenv("NEBIUS_VLM_MODEL", "")
    with pytest.raises(UpstreamError, match="NEBIUS_VLM_MODEL"):
        await nebius_client.describe_image("s", "u", "data:image/png;base64,AA")
