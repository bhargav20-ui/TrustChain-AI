import json
import tempfile
import unittest
from pathlib import Path
import store
from engine import assess, verify


class ReleaseChecks(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((Path(__file__).resolve().parents[1] / "demo.json").read_text())
        self.case["policy"]["minimum_confidence"] = 0

    def test_blockers(self):
        for claim in ("An open P0 defect blocks release", "Critical bug remains unresolved", "SEV-1 incident is active"):
            self.case["evidence"][-1].update(claim=claim, severity="medium")
            self.assertEqual(assess(self.case)["critical_blockers"], ["E3"])

    def test_negation(self):
        self.case["evidence"][-1].update(claim="No unresolved critical production-blocking defect exists", severity="low")
        self.assertFalse(assess(self.case)["critical_blockers"])

    def test_demo_sessions(self):
        with tempfile.TemporaryDirectory() as folder:
            token = store.session_db.set(Path(folder) / "first.db")
            try:
                store.initialize()
                trace = store.assess_and_save(self.case)
                self.assertTrue(verify(trace))
                self.assertEqual(trace["decision"], "REVIEW")
                store.session_db.set(Path(folder) / "second.db")
                store.initialize()
                self.assertEqual(store.cases(), [])
            finally:
                store.session_db.reset(token)
