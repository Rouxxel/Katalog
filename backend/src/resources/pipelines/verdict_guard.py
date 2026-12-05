"""Code-side enforcement of the citation rule and verdict consistency for verification reports."""

from collections.abc import Sequence

from src.models.card_models import FactClaimResult, SourceCitation, VerificationReport

_UNVERIFIED = "UNVERIFIED"
_POSITIVE = ("VERIFIED", "MOSTLY_ACCURATE")
# Worst first, used to break ties between equally common claim verdicts.
_WORST_FIRST = ("MISLEADING", "DISPUTED")


def _consistent_overall(overall: str, claim_verdicts: Sequence[str]) -> str:
    """Return ``overall`` adjusted so it does not contradict ``claim_verdicts`` (UNVERIFIED ignored)."""
    known = [verdict for verdict in claim_verdicts if verdict != _UNVERIFIED]
    if len(claim_verdicts) == 1:
        return claim_verdicts[0]
    if overall == "VERIFIED" and any(verdict != "VERIFIED" for verdict in known):
        overall = "MOSTLY_ACCURATE"
    if overall in _POSITIVE and not any(verdict in _POSITIVE for verdict in known):
        counts = {verdict: known.count(verdict) for verdict in _WORST_FIRST}
        overall = max(_WORST_FIRST, key=lambda verdict: (counts[verdict], -_WORST_FIRST.index(verdict)))
    return overall


def apply(report: VerificationReport, citations: Sequence[SourceCitation]) -> VerificationReport:
    """Return a copy of ``report`` whose verdicts are backed by real citations.

    Rules:
    - Citation ids that are not present in ``citations`` are dropped from every claim.
    - A claim left with no citation ids becomes ``UNVERIFIED``.
    - If every claim is ``UNVERIFIED`` (or there are no claims), the overall verdict is ``UNVERIFIED``.
    - If ``citations`` is empty, every claim and the overall verdict are ``UNVERIFIED``.

    Then the overall verdict is made consistent with the claims (the model still decides within that):
    - With one claim the overall verdict equals that claim's verdict.
    - ``VERIFIED`` requires every claim to be ``VERIFIED``; otherwise it becomes ``MOSTLY_ACCURATE``.
    - If no claim is ``VERIFIED`` or ``MOSTLY_ACCURATE`` the overall cannot be either; it becomes the most
      common claim verdict, ties going to the worse one.
    - ``UNVERIFIED`` claims carry no information and are ignored when other claims have verdicts.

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
    else:
        overall = _consistent_overall(overall, [claim.verdict for claim in guarded_claims])

    return report.model_copy(update={"claims": guarded_claims, "overall_verdict": overall})
