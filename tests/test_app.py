from pathlib import Path

from streamlit.testing.v1 import AppTest

import storage


def test_six_screens_and_sample_decision(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "app.db")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    assert not app.exception and not app.error
    app.toggle[0].set_value(True).run()
    assert not app.exception and not app.error
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert storage.get_metrics()["total_decisions"] == 1
    for page in ("Audit Explorer", "Outcome Learning", "Evaluation Lab", "Monitoring", "Method & Requirements"):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception and not app.error, page


def test_release_demo_persists_review_and_replays(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "release.db")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    app.toggle[0].set_value(True).run()
    next(widget for widget in app.selectbox if widget.label == "Demo case").set_value("Software release blocker").run()
    app.button[0].click().run()
    assert not app.exception and not app.error
    trace = storage.get_decision(storage.list_decisions()[0]["trace_id"])
    assert trace["decision"] == "REVIEW"
    assert trace["critical_blocker_ids"] == ["BLOCKER-QA"]
    assert trace["conflicts"] == []
    app.sidebar.radio[0].set_value("Audit Explorer").run()
    next(button for button in app.button if button.label == "Replay saved decision").click().run()
    assert any("Replay matched" in message.value for message in app.success)

    app.sidebar.radio[0].set_value("Outcome Learning").run()
    next(widget for widget in app.selectbox if widget.label == "Verified actual outcome").set_value("REJECT")
    next(button for button in app.button if button.label == "Record verified outcome and update learning").click().run()
    assert not app.exception and not app.error
    assert storage.list_decisions(awaiting_outcome=True) == []
    assert storage.get_outcome(trace["trace_id"])["actual"] == "REJECT"
    assert any("Verified outcome saved" in message.value for message in app.success)
