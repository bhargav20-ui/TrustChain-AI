import json
from pathlib import Path

import pytest

from engine import assess, verify
import store


def demo():
    return json.loads((Path(__file__).resolve().parents[1] / "demo.json").read_text())


def test_release_blocker_overrides_positive_prediction():
    case = demo()
    case["policy"]["minimum_confidence"] = 0
    case["evidence"][-1]["severity"] = "medium"
    trace = assess(case)
    assert trace["prediction"] == "APPROVE"
    assert trace["decision"] == "REVIEW"
    assert trace["critical_blockers"] == ["E3"]
    assert trace["conflicts"] == []


def test_approval_rejection_conflict_and_missing():
    case = demo()
    case["evidence"].pop()
    assert assess(case)["decision"] == "APPROVE"
    for record in case["evidence"]:
        record["stance"] = "oppose"
    assert assess(case)["decision"] == "REJECT"
    case["evidence"][1].update(topic=case["evidence"][0]["topic"], stance="support")
    assert assess(case)["conflicts"] == [["E1", "E2"]]
    case["evidence"].pop()
    assert assess(case)["missing_categories"] == ["operations"]


def test_feedback_changes_future_confidence_and_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUSTCHAIN_DB", str(tmp_path / "audit.sqlite3"))
    store.initialize()
    case = demo()
    first = store.assess_and_save(case)
    assert verify(first)
    feedback = store.record_outcome(first["id"], "REJECT", "Incident 421")
    assert feedback["comparison"] == "FALSE_APPROVAL"
    assert feedback["source_alignment"] == {"ci": False, "operations": False, "qa": True}
    with pytest.raises(ValueError, match="already"):
        store.record_outcome(first["id"], "REJECT", "Duplicate")
    later = store.assess_and_save(case)
    assert later["confidence"] < first["confidence"]
    assert later["history_snapshot"]["qa"] == [1, 1]
    assert assess(first["case"], first["history_snapshot"])["decision"] == first["decision"]
    assert store.read(first["id"])[1] == feedback
    first["decision"] = "APPROVE"
    assert not verify(first)


def test_duplicate_or_invalid_evidence_rejected():
    case = demo()
    case["evidence"] += [case["evidence"][0].copy()]
    with pytest.raises(ValueError, match="Duplicate"):
        assess(case)
    case["evidence"][0] = case["evidence"][0] | {"reliability": 2}
    with pytest.raises(ValueError, match="reliability"):
        assess(case)


def test_streamlit_release_and_outcome(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("TRUSTCHAIN_DB", str(tmp_path / "audit.sqlite3"))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    app.toggle[0].set_value(True).run()
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert app.metric[0].value == "REVIEW"
    app.sidebar.radio[0].set_value("Audit and outcomes").run()
    app.button[0].click().run()
    assert any("Replay matched" in item.value for item in app.success)
    app.selectbox[1].set_value("REJECT")
    app.text_input[0].set_value("Verified incident")
    app.button[1].click().run()
    assert not app.exception and not app.error
    assert store.read(store.cases()[0]["id"])[1]["actual"] == "REJECT"
