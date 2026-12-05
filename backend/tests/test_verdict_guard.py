from src.models.card_models import FactClaimResult, SourceCitation, VerificationReport
from src.resources.pipelines import verdict_guard


def _citation(cid: int) -> SourceCitation:
    return SourceCitation(id=cid, title=f"t{cid}", url=f"https://example.org/{cid}", domain="example.org", snippet="s")


def _claim(verdict: str, ids: list[int], text: str = "c") -> FactClaimResult:
    return FactClaimResult(claim=text, verdict=verdict, explanation="e", citation_ids=ids)


def _report(claims: list[FactClaimResult], overall: str = "VERIFIED") -> VerificationReport:
    return VerificationReport(overall_verdict=overall, confidence_note="n", claims=claims, missing_context="m")


def test_valid_citations_are_kept():
    report = _report([_claim("VERIFIED", [1, 2]), _claim("DISPUTED", [2])], overall="MOSTLY_ACCURATE")
    result = verdict_guard.apply(report, [_citation(1), _citation(2)])
    assert [c.citation_ids for c in result.claims] == [[1, 2], [2]]
    assert [c.verdict for c in result.claims] == ["VERIFIED", "DISPUTED"]
    assert result.overall_verdict == "MOSTLY_ACCURATE"


def test_nonexistent_id_is_dropped():
    report = _report([_claim("VERIFIED", [1, 9])])
    result = verdict_guard.apply(report, [_citation(1)])
    assert result.claims[0].citation_ids == [1]
    assert result.claims[0].verdict == "VERIFIED"


def test_claim_with_only_invalid_id_becomes_unverified():
    report = _report([_claim("VERIFIED", [9]), _claim("VERIFIED", [1])])
    result = verdict_guard.apply(report, [_citation(1)])
    assert result.claims[0].verdict == "UNVERIFIED"
    assert result.claims[0].citation_ids == []
    assert result.claims[1].verdict == "VERIFIED"
    assert result.overall_verdict == "VERIFIED"


def test_claim_without_ids_becomes_unverified():
    result = verdict_guard.apply(_report([_claim("MISLEADING", []), _claim("VERIFIED", [1])]), [_citation(1)])
    assert result.claims[0].verdict == "UNVERIFIED"


def test_all_unverified_forces_overall_unverified():
    report = _report([_claim("VERIFIED", [9]), _claim("UNVERIFIED", [])], overall="VERIFIED")
    result = verdict_guard.apply(report, [_citation(1)])
    assert result.overall_verdict == "UNVERIFIED"


def test_empty_citations_force_everything_unverified():
    report = _report([_claim("VERIFIED", [1]), _claim("DISPUTED", [2])])
    result = verdict_guard.apply(report, [])
    assert all(c.verdict == "UNVERIFIED" and c.citation_ids == [] for c in result.claims)
    assert result.overall_verdict == "UNVERIFIED"


def test_no_claims_gives_unverified_overall():
    result = verdict_guard.apply(_report([], overall="VERIFIED"), [_citation(1)])
    assert result.overall_verdict == "UNVERIFIED"


def test_input_is_not_mutated():
    report = _report([_claim("VERIFIED", [1, 9]), _claim("VERIFIED", [9])])
    citations = [_citation(1)]
    before = report.model_dump()
    before_citations = [c.model_dump() for c in citations]
    result = verdict_guard.apply(report, citations)
    assert report.model_dump() == before
    assert [c.model_dump() for c in citations] == before_citations
    assert result is not report
    assert result.claims is not report.claims


def test_single_claim_overall_matches_claim_verdict():
    result = verdict_guard.apply(_report([_claim("MISLEADING", [1])], overall="VERIFIED"), [_citation(1)])
    assert result.overall_verdict == "MISLEADING"


def test_overall_verified_with_a_disputed_claim_becomes_mostly_accurate():
    claims = [_claim("VERIFIED", [1]), _claim("VERIFIED", [1]), _claim("DISPUTED", [1])]
    result = verdict_guard.apply(_report(claims, overall="VERIFIED"), [_citation(1)])
    assert result.overall_verdict == "MOSTLY_ACCURATE"


def test_all_verified_keeps_overall_verified():
    claims = [_claim("VERIFIED", [1]), _claim("VERIFIED", [1])]
    result = verdict_guard.apply(_report(claims, overall="VERIFIED"), [_citation(1)])
    assert result.overall_verdict == "VERIFIED"


def test_unverified_claims_are_ignored_when_checking_verified_overall():
    claims = [_claim("VERIFIED", [1]), _claim("VERIFIED", [9])]
    result = verdict_guard.apply(_report(claims, overall="VERIFIED"), [_citation(1)])
    assert result.overall_verdict == "VERIFIED"


def test_disputed_and_misleading_tie_goes_to_the_worse_verdict():
    claims = [_claim("DISPUTED", [1]), _claim("MISLEADING", [1])]
    result = verdict_guard.apply(_report(claims, overall="MOSTLY_ACCURATE"), [_citation(1)])
    assert result.overall_verdict == "MISLEADING"


def test_most_common_claim_verdict_wins_when_no_claim_is_positive():
    claims = [_claim("DISPUTED", [1]), _claim("DISPUTED", [1]), _claim("MISLEADING", [1])]
    result = verdict_guard.apply(_report(claims, overall="VERIFIED"), [_citation(1)])
    assert result.overall_verdict == "DISPUTED"


def test_negative_overall_is_left_alone_when_claims_are_mixed():
    claims = [_claim("VERIFIED", [1]), _claim("MISLEADING", [1])]
    result = verdict_guard.apply(_report(claims, overall="DISPUTED"), [_citation(1)])
    assert result.overall_verdict == "DISPUTED"
