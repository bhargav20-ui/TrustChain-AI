import pytest

from engine import (
    evaluate_decision, find_conflicts, normalize_evidence,
    attribute_outcome, beta_posterior_mean,
)

BASE_POLICY = {
    "required_categories": ["identity", "compliance", "financial"],
    "minimum_confidence": 55,
    "minimum_decision_margin": 0.08,
}


def clean_approve_evidence():
    return [
        {"id":"E1","claim":"Company identity verified in official registry","stance":"support","category":"identity","source":"Registry","reliability":0.96},
        {"id":"E2","claim":"No active compliance alerts found","stance":"support","category":"compliance","source":"Compliance API","reliability":0.94},
        {"id":"E3","claim":"Bank ownership matches the registered company","stance":"support","category":"financial","source":"Bank API","reliability":0.92},
        {"id":"E4","claim":"One minor delayed shipment recorded","stance":"oppose","category":"operational","source":"Operations DB","reliability":0.35},
    ]


def test_clean_evidence_can_approve():
    trace = evaluate_decision("Vendor A", "Approve?", clean_approve_evidence(), BASE_POLICY)
    assert trace["decision"] == "APPROVE"
    assert trace["confidence"] > 55
    assert trace["review_required"] is False


def test_conflicting_evidence_forces_review():
    evidence = clean_approve_evidence()
    evidence.append({"id":"E5","claim":"No active compliance alerts found for the vendor","stance":"oppose","category":"compliance","source":"Second compliance feed","reliability":0.9})
    trace = evaluate_decision("Vendor A", "Compliant?", evidence, BASE_POLICY)
    assert trace["decision"] == "REVIEW"
    assert trace["conflicts"]
    assert "Conflicting evidence detected" in trace["review_reasons"]


def test_missing_required_category_forces_review():
    evidence = clean_approve_evidence()
    evidence = [e for e in evidence if e["category"] != "financial"]
    trace = evaluate_decision("Vendor A", "Approve?", evidence, BASE_POLICY)
    assert trace["decision"] == "REVIEW"
    assert "financial" in trace["evidence_summary"]["missing_categories"]


def test_low_margin_forces_review():
    evidence = [
        {"id":"E1","claim":"Identity verified","stance":"support","category":"identity","source":"S1","reliability":0.75},
        {"id":"E2","claim":"Compliance issue needs clarification","stance":"oppose","category":"compliance","source":"S2","reliability":0.74},
        {"id":"E3","claim":"Bank record appears valid","stance":"support","category":"financial","source":"S3","reliability":0.75},
        {"id":"E4","claim":"Tax filing delay requires follow up","stance":"oppose","category":"tax","source":"S4","reliability":0.75},
    ]
    trace = evaluate_decision("Vendor B", "Approve?", evidence, {**BASE_POLICY, "minimum_decision_margin": 0.2})
    assert trace["decision"] == "REVIEW"


def test_high_impact_policy_forces_review():
    trace = evaluate_decision("Vendor A", "Approve?", clean_approve_evidence(), {**BASE_POLICY, "high_impact": True})
    assert trace["decision"] == "REVIEW"
    assert any("High-impact" in x for x in trace["review_reasons"])


def test_missing_counter_evidence_forces_review():
    evidence = [e for e in clean_approve_evidence() if e["stance"] == "support"]
    trace = evaluate_decision("Vendor A", "Approve?", evidence, BASE_POLICY)
    assert trace["decision"] == "REVIEW"
    assert "No counter-evidence supplied" in trace["review_reasons"]


def test_duplicate_evidence_ids_rejected():
    evidence = clean_approve_evidence()
    evidence[1]["id"] = evidence[0]["id"]
    with pytest.raises(ValueError, match="unique"):
        evaluate_decision("Vendor A", "Approve?", evidence, BASE_POLICY)


def test_bad_reliability_rejected():
    with pytest.raises(ValueError, match="between 0 and 1"):
        normalize_evidence({"claim":"Something", "stance":"support", "source":"Test", "reliability":1.5})


def test_missing_source_rejected():
    with pytest.raises(ValueError, match="source is required"):
        normalize_evidence({"claim":"Something", "stance":"support"})


def test_conflict_heuristic_only_flags_opposing_overlap():
    a = normalize_evidence({"id":"A", "claim":"Vendor has an active sanctions notice", "stance":"oppose", "source":"S1"})
    b = normalize_evidence({"id":"B", "claim":"Vendor has an active sanctions notice", "stance":"support", "source":"S2"})
    c = normalize_evidence({"id":"C", "claim":"Vendor has an active sanctions notice", "stance":"oppose", "source":"S3"})
    assert len(find_conflicts([a, b, c])) == 2


def test_trace_contains_provenance_graph_and_score_breakdown():
    trace = evaluate_decision("Vendor A", "Approve?", clean_approve_evidence(), BASE_POLICY)
    assert len(trace["provenance"]["input_sha256"]) == 64
    assert len(trace["provenance"]["trace_sha256"]) == 64
    assert trace["evidence_graph"]["nodes"]
    assert "weighted_raw_score" in trace["score_components"]
    assert trace["confidence_type"] == "heuristic_score_not_calibrated_probability"


def test_outcome_error_attribution_false_positive():
    trace = evaluate_decision("Vendor A", "Approve?", clean_approve_evidence(), BASE_POLICY)
    feedback = attribute_outcome(trace, "REJECT", "Auditor", "A verified compliance issue was later confirmed.")
    assert feedback["error_type"] == "FALSE_POSITIVE"
    assert feedback["correct"] is False
    assert feedback["source_attribution"]


def test_outcome_error_attribution_false_negative():
    evidence = [
        {"id":"E1","claim":"Identity mismatch confirmed","stance":"oppose","category":"identity","source":"Registry","reliability":0.99},
        {"id":"E2","claim":"Active sanctions warning confirmed","stance":"oppose","category":"compliance","source":"Compliance","reliability":0.99},
        {"id":"E3","claim":"Bank ownership mismatch confirmed","stance":"oppose","category":"financial","source":"Bank","reliability":0.99},
        {"id":"E4","claim":"One minor admin field is complete","stance":"support","category":"operational","source":"Portal","reliability":0.2},
    ]
    trace = evaluate_decision("Vendor X", "Approve?", evidence, BASE_POLICY)
    assert trace["decision"] == "REJECT"
    feedback = attribute_outcome(trace, "APPROVE")
    assert feedback["error_type"] == "FALSE_NEGATIVE"


def test_review_outcome_is_unresolved_not_forced_binary_error():
    trace = evaluate_decision("Vendor A", "Approve?", clean_approve_evidence(), {**BASE_POLICY, "high_impact": True})
    feedback = attribute_outcome(trace, "APPROVE")
    assert feedback["error_type"] == "UNRESOLVED_REVIEW"
    assert feedback["correct"] is None


def test_source_attribution_is_one_observation_per_source():
    evidence = clean_approve_evidence()
    evidence[1]["source"] = "Registry"
    trace = evaluate_decision("Vendor A", "Approve?", evidence, BASE_POLICY)
    feedback = attribute_outcome(trace, "APPROVE")
    assert sum(x["source"] == "Registry" for x in feedback["source_attribution"]) == 1


def test_beta_posterior_and_source_learning_are_bounded():
    assert beta_posterior_mean({"correct": 0, "incorrect": 0}) == 0.5
    assert beta_posterior_mean({"correct": 1, "incorrect": 0}) == 0.6
    trace = evaluate_decision("Vendor A", "Approve?", clean_approve_evidence(), BASE_POLICY,
                              {"Registry": {"correct": 8, "incorrect": 1}})
    registry = next(e for e in trace["evidence"] if e["source"] == "Registry")
    assert registry["source_feedback_count"] == 9
    assert 0 <= registry["effective_reliability"] <= 1
    assert registry["effective_reliability"] != registry["declared_reliability"]


def test_benchmark_contains_review_and_final_decisions():
    from evaluation import run_benchmark
    report = run_benchmark()
    assert report["case_count"] >= 6
    assert report["review_count"] > 0
    assert report["decided_count"] > 0
    assert report["decision_coverage"] is not None


def test_mixed_source_evidence_does_not_get_forced_learning_label():
    evidence = [
        {"id":"E1","claim":"Identity verified","stance":"support","category":"identity","source":"MixedSource","reliability":0.8},
        {"id":"E2","claim":"A different unrelated compliance issue exists","stance":"oppose","category":"compliance","source":"MixedSource","reliability":0.8},
        {"id":"E3","claim":"Bank record matches","stance":"support","category":"financial","source":"Bank","reliability":0.9},
        {"id":"E4","claim":"An operational delay was noted","stance":"oppose","category":"operational","source":"Ops","reliability":0.3},
    ]
    trace = evaluate_decision("Vendor Mixed", "Approve?", evidence, BASE_POLICY)
    feedback = attribute_outcome(trace, "APPROVE")
    mixed = next(x for x in feedback["source_attribution"] if x["source"] == "MixedSource")
    assert mixed["directionally_aligned_with_actual"] is None


@pytest.mark.parametrize(("mode", "high_impact", "expected"), [
    ("review", False, "REVIEW"), ("veto", False, "REJECT"), ("veto", True, "REVIEW"),
])
def test_critical_release_blocker_preempts_score(mode, high_impact, expected):
    evidence = clean_approve_evidence()
    evidence.append({"id": "B1", "claim": "An unresolved critical production-blocking defect exists.",
                     "source": "Release audit", "stance": "oppose", "reliability": 0.05})
    trace = evaluate_decision("Release", "Ship?", evidence, {
        **BASE_POLICY, "critical_evidence_policy": mode, "high_impact": high_impact,
    })
    assert trace["decision"] == expected
    assert trace["confidence"] > 70
    assert trace["net_score"] > BASE_POLICY.get("approval_threshold", 0.12)
    assert trace["conflicts"] == []
    assert trace["critical_blocker_ids"] == ["B1"]
    assert trace["evidence"][-1]["severity"] == "critical"
    if mode == "review":
        assert any("B1" in reason for reason in trace["review_reasons"])


def test_explicit_critical_severity_does_not_depend_on_wording():
    evidence = clean_approve_evidence()
    evidence[-1].update(severity="critical", claim="Ticket 822 is still open")
    trace = evaluate_decision("Release", "Ship?", evidence, BASE_POLICY)
    assert trace["decision"] == "REVIEW"
    assert trace["evidence"][-1]["decision_weight"] == 0.7


def test_shared_claim_key_flags_lexically_different_claims():
    evidence = clean_approve_evidence()
    evidence[0]["claim_key"] = evidence[-1]["claim_key"] = "delivery_status"
    trace = evaluate_decision("Release", "Ship?", evidence, BASE_POLICY)
    assert trace["conflicts"][0]["detector"] == "shared_claim_key"
    assert trace["decision"] == "REVIEW"


def test_duplicate_evidence_content_rejected():
    evidence = clean_approve_evidence()
    evidence.append({**evidence[0], "id": "duplicate"})
    with pytest.raises(ValueError, match="Duplicate evidence"):
        evaluate_decision("Release", "Ship?", evidence, BASE_POLICY)


def test_invalid_severity_rejected():
    with pytest.raises(ValueError, match="severity"):
        normalize_evidence({"claim": "Test", "source": "QA", "severity": "urgent"})


@pytest.mark.parametrize("policy", [
    {"high_impact": "false"}, {"required_categories": "quality"},
    {"minimum_evidence_items": 2.5}, {"minimum_confidence": float("nan")},
    {"critical_evidence_policy": "allow"},
])
def test_invalid_policy_is_rejected(policy):
    with pytest.raises(ValueError):
        evaluate_decision("Release", "Ship?", clean_approve_evidence(), policy)


def test_low_confidence_and_insufficient_evidence_are_explained():
    trace = evaluate_decision("Release", "Ship?", clean_approve_evidence()[:1],
                              {**BASE_POLICY, "minimum_confidence": 100})
    assert trace["decision"] == "REVIEW"
    assert any("below policy minimum" in reason for reason in trace["review_reasons"])
    assert any("evidence item(s)" in reason for reason in trace["missing_information"])


def test_trace_validation_detects_content_changes():
    from engine import verify_trace

    trace = evaluate_decision("Release", "Ship?", clean_approve_evidence(), BASE_POLICY)
    assert verify_trace(trace)
    trace["evidence"][0]["severity"] = "critical"
    assert not verify_trace(trace)


def test_bundled_benchmark_meets_expected_policy_labels():
    from evaluation import run_benchmark

    report = run_benchmark()
    assert report["decision_accuracy"] == 1.0
    assert report["unexpected_finalizations"] == 0
    assert report["false_positive"] == report["false_negative"] == 0


def test_replay_uses_saved_source_history():
    from engine import replay_matches

    trace = evaluate_decision("Release", "Ship?", clean_approve_evidence(), BASE_POLICY,
                              {"Registry": {"correct": 2, "incorrect": 8}})
    assert replay_matches(trace)
