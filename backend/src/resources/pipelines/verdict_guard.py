"""Code-side enforcement of the citation rule for verification reports."""

from collections.abc import Sequence

from src.models.card_models import FactClaimResult, SourceCitation, VerificationReport

_UNVERIFIED = "UNVERIFIED"


def apply(report: VerificationReport, citations: Sequence[SourceCitation]) -> VerificationReport:
    """Return a copy of ``report`` whose verdicts are backed by real citations.

    Rules:
    - Citation ids that are not present in ``citations`` are dropped from every claim.
    - A claim left with no citation ids becomes ``UNVERIFIED``.
    - If every claim is ``UNVERIFIED`` (or there are no claims), the overall verdict is ``UNVERIFIED``.
    - If ``citations`` is empty, every claim and the overall verdict are ``UNVERIFIED``.

    Pure function: ``report`` and ``citations`` are not modified.
    """
    valid_ids = {citation.id for citation in citations}
    guarded_claims: list[FactClaimResult] = []
    for claim in report.claims:
        kept_ids = [cid for cid in claim.citation_ids if cid in valid_ids]
        verdict = claim.verdict if kept_ids else _UNVERIFIED
        guarded_claims.append(claim.model_copy(update={"citation_ids": kept_ids, "verdict": verdict}))

    overall = report.overall_verdict
    if all(claim.verdict == _UNVERIFIED for claim in guarded_claims):
        overall = _UNVERIFIED

    return report.model_copy(update={"claims": guarded_claims, "overall_verdict": overall})
