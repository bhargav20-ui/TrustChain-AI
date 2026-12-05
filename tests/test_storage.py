import pytest
import storage
from engine import evaluate_decision, attribute_outcome


def make_trace():
    evidence = [
        {"id":"E1","claim":"Identity verified in registry","stance":"support","category":"identity","source":"Registry","reliability":0.96},
        {"id":"E2","claim":"No adverse compliance entry found","stance":"support","category":"compliance","source":"Compliance feed","reliability":0.94},
        {"id":"E3","claim":"Bank ownership matches entity","stance":"support","category":"financial","source":"Bank API","reliability":0.92},
        {"id":"E4","claim":"Minor delivery delay recorded","stance":"oppose","category":"operational","source":"Operations DB","reliability":0.25},
    ]
    return evaluate_decision("Test vendor", "Approve?", evidence,
                             {"required_categories":["identity","compliance","financial"], "minimum_confidence":50})


def setup_db(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.db")
    storage.init_db()


def test_decision_and_feedback_persist_and_update_source_stats(monkeypatch, tmp_path):
    setup_db(monkeypatch, tmp_path)
    trace = make_trace()
    storage.save_decision(trace)
    assert storage.get_decision(trace["trace_id"])["trace_id"] == trace["trace_id"]
    feedback = attribute_outcome(trace, "APPROVE")
    assert storage.save_outcome(feedback) is True
    assert storage.save_outcome(feedback) is False
    stats = storage.get_source_stats()
    assert stats
    assert storage.get_outcome(trace["trace_id"])["actual"] == "APPROVE"
    metrics = storage.get_metrics()
    assert metrics["total_decisions"] == 1
    assert metrics["feedback_count"] == 1


def test_feedback_cannot_reference_missing_trace(monkeypatch, tmp_path):
    setup_db(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="does not exist"):
        storage.save_outcome({"trace_id":"missing"})


def test_operational_events_and_health_check(monkeypatch, tmp_path):
    setup_db(monkeypatch, tmp_path)
    storage.log_event("ERROR", "test_failure", "Simulated failure", {"retryable": True})
    health = storage.health_check()
    assert health["status"] == "healthy"
    assert storage.list_events()[0]["event_type"] == "test_failure"
