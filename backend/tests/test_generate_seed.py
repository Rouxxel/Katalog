import importlib.util
import json
import tempfile
from pathlib import Path

from src.models.card_models import (
    ExplanationSections,
    FactClaimResult,
    LibraryCardDraft,
    VerificationReport,
)
from src.resources.pipelines import explain_pipeline, verify_pipeline

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "generate_seed.py"


def load_script():
    spec = importlib.util.spec_from_file_location("generate_seed", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def fake_explain(source, report_step):
    report_step("consulting_archives")
    return LibraryCardDraft(
        mode="explain",
        source_type=source.source_type,
        source_label=source.label,
        title=f"Explained: {source.text}",
        tags=["science", "explainer"],
        summary="A summary.",
        explanation_sections=ExplanationSections(
            mental_model="m", deep_dive="d", nuances_and_misconceptions="n", curiosity_prompt="c"
        ),
    )


async def fake_verify(source, report_step=None):
    return LibraryCardDraft(
        mode="verify",
        source_type=source.source_type,
        source_label=source.label,
        title=f"Checked: {source.text}",
        tags=["myth", "science"],
        summary="A summary.",
        verification_report=VerificationReport(
            overall_verdict="MISLEADING",
            confidence_note="High.",
            claims=[FactClaimResult(claim=source.text, verdict="MISLEADING", explanation="No.", citation_ids=[])],
            missing_context="None.",
        ),
    )


async def test_generator_writes_four_valid_drafts(monkeypatch):
    monkeypatch.setattr(explain_pipeline, "run", fake_explain)
    monkeypatch.setattr(verify_pipeline, "run", fake_verify)
    script = load_script()

    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "seed_cards.json"
        await script.main(output)
        data = json.loads(output.read_text(encoding="utf-8"))

    assert isinstance(data, list)
    assert len(data) == 4
    drafts = [LibraryCardDraft.model_validate(entry) for entry in data]
    assert [draft.mode for draft in drafts] == ["explain", "explain", "verify", "verify"]
    assert drafts[0].title == "Explained: How do mRNA vaccines work?"
    assert drafts[3].title == "Checked: Humans only use 10% of their brains."
