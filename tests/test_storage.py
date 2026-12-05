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


def test_feedback_failure_rolls_back_and_retry_learns_once(monkeypatch, tmp_path):
    import sqlite3

    setup_db(monkeypatch, tmp_path)
    trace = make_trace()
    storage.save_decision(trace)
    feedback = attribute_outcome(trace, "APPROVE")
    with storage.transaction() as connection:
        connection.execute("""
            CREATE TRIGGER simulated_failure BEFORE INSERT ON source_feedback
            BEGIN SELECT RAISE(ABORT, 'simulated storage failure'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="simulated storage failure"):
        storage.save_outcome(feedback)
    assert storage.get_outcome(trace["trace_id"]) is None
    assert storage.get_source_stats() == {}
    with storage.transaction() as connection:
        connection.execute("DROP TRIGGER simulated_failure")
    assert storage.save_outcome(feedback)
    assert not storage.save_outcome(feedback)
    assert storage.get_source_stats()["Registry"] == {"correct": 1, "incorrect": 0}


def test_corrupted_trace_is_detected_on_read(monkeypatch, tmp_path):
    setup_db(monkeypatch, tmp_path)
    trace = make_trace()
    storage.save_decision(trace)
    with storage.transaction() as connection:
        connection.execute("UPDATE decisions SET trace_json = replace(trace_json, 'Test vendor', 'Edited')")
    with pytest.raises(ValueError, match="integrity"):
        storage.get_decision(trace["trace_id"])


def test_database_recovers_after_path_becomes_available(monkeypatch, tmp_path):
    import sqlite3

    path = tmp_path / "audit.db"
    path.mkdir()
    monkeypatch.setattr(storage, "DB_PATH", path)
    with pytest.raises(sqlite3.OperationalError):
        storage.init_db()
    path.rmdir()
    storage.init_db()
    trace = make_trace()
    storage.save_decision(trace)
    assert storage.get_decision(trace["trace_id"]) == trace


def test_restore_snapshot_preserves_decision_and_feedback(monkeypatch, tmp_path):
    from scripts.backup_db import snapshot

    setup_db(monkeypatch, tmp_path)
    trace = make_trace()
    storage.save_decision(trace)
    storage.save_outcome(attribute_outcome(trace, "APPROVE"))
    backup = tmp_path / "snapshot.db"
    restored = tmp_path / "restored.db"
    snapshot(storage.DB_PATH, backup)
    snapshot(backup, restored)
    with pytest.raises(FileExistsError):
        snapshot(backup, restored)
    monkeypatch.setattr(storage, "DB_PATH", restored)
    assert storage.get_decision(trace["trace_id"]) == trace
    assert storage.get_source_stats()["Registry"]["correct"] == 1
