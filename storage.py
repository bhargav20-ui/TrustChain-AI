"""SQLite persistence with idempotent outcome feedback."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from engine import verify_trace

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("TRUSTCHAIN_DB_PATH", str(ROOT / "data" / "trustchain.db")))


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.Error:
        conn.close()
        raise
    return conn


@contextmanager
def transaction():
    conn = connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with transaction() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS decisions (
            trace_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            subject TEXT NOT NULL,
            decision TEXT NOT NULL,
            confidence REAL NOT NULL,
            latency_ms REAL NOT NULL DEFAULT 0,
            input_hash TEXT NOT NULL,
            trace_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_decisions_created ON decisions(created_at DESC);
        CREATE TABLE IF NOT EXISTS outcomes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trace_id TEXT NOT NULL UNIQUE REFERENCES decisions(trace_id),
            recorded_at TEXT NOT NULL,
            actual TEXT NOT NULL,
            correct INTEGER,
            error_type TEXT NOT NULL,
            outcome_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS source_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trace_id TEXT NOT NULL REFERENCES decisions(trace_id),
            source TEXT NOT NULL,
            aligned INTEGER NOT NULL,
            recorded_at TEXT NOT NULL,
            UNIQUE(trace_id, source)
        );
        CREATE INDEX IF NOT EXISTS idx_source_feedback_source ON source_feedback(source);
        CREATE TABLE IF NOT EXISTS operational_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recorded_at TEXT NOT NULL,
            level TEXT NOT NULL,
            event_type TEXT NOT NULL,
            message TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_events_recorded ON operational_events(recorded_at DESC);
        """)


def save_decision(trace: dict[str, Any]) -> None:
    if not verify_trace(trace):
        raise ValueError("Decision trace failed integrity verification")
    with transaction() as c:
        c.execute(
            "INSERT INTO decisions(trace_id,created_at,subject,decision,confidence,latency_ms,input_hash,trace_json) VALUES(?,?,?,?,?,?,?,?)",
            (trace["trace_id"], trace["created_at"], trace["subject"], trace["decision"], trace["confidence"],
             trace.get("performance", {}).get("evaluation_latency_ms", 0), trace["provenance"]["input_sha256"], json.dumps(trace)),
        )
        c.execute("INSERT INTO operational_events(recorded_at,level,event_type,message,details_json) VALUES(?,?,?,?,?)",
                  (trace["created_at"], "INFO", "decision_created", "Decision evaluated and audit trace persisted", json.dumps({"trace_id": trace["trace_id"], "decision": trace["decision"]})))


def list_decisions(limit: int = 200, *, awaiting_outcome: bool = False) -> list[dict[str, Any]]:
    with transaction() as c:
        rows = c.execute(
            """SELECT trace_id, created_at, subject, decision, confidence, latency_ms
               FROM decisions
               WHERE NOT ? OR NOT EXISTS (
                   SELECT 1 FROM outcomes WHERE outcomes.trace_id = decisions.trace_id
               )
               ORDER BY created_at DESC LIMIT ?""",
            (awaiting_outcome, max(1, min(int(limit), 1000))),
        ).fetchall()
    return [dict(row) for row in rows]


def get_decision(trace_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        row = c.execute("SELECT trace_json FROM decisions WHERE trace_id=?", (trace_id,)).fetchone()
    if not row:
        return None
    trace = json.loads(row["trace_json"])
    if not verify_trace(trace):
        raise ValueError("Stored decision trace failed integrity verification")
    return trace


def get_outcome(trace_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        row = c.execute("SELECT outcome_json FROM outcomes WHERE trace_id=?", (trace_id,)).fetchone()
    return json.loads(row["outcome_json"]) if row else None


def save_outcome(outcome: dict[str, Any]) -> bool:
    """Save once per decision; source feedback is written in the same transaction.

    Returns False if feedback already exists, preventing accidental double learning.
    """
    trace = get_decision(outcome["trace_id"])
    if not trace:
        raise ValueError("Cannot record feedback: decision trace does not exist")
    with transaction() as c:
        inserted = c.execute("INSERT INTO outcomes(trace_id,recorded_at,actual,correct,error_type,outcome_json) VALUES(?,?,?,?,?,?) ON CONFLICT(trace_id) DO NOTHING",
                  (outcome["trace_id"], outcome["recorded_at"], outcome["actual"],
                   None if outcome["correct"] is None else int(outcome["correct"]), outcome["error_type"], json.dumps(outcome)))
        if not inserted.rowcount:
            return False
        for row in outcome.get("source_attribution", []):
            if row.get("directionally_aligned_with_actual") is None:
                continue  # mixed evidence from a source is not a valid learning label
            c.execute("INSERT INTO source_feedback(trace_id,source,aligned,recorded_at) VALUES(?,?,?,?)",
                      (outcome["trace_id"], row["source"], int(row["directionally_aligned_with_actual"]), outcome["recorded_at"]))
        c.execute("INSERT INTO operational_events(recorded_at,level,event_type,message,details_json) VALUES(?,?,?,?,?)",
                  (outcome["recorded_at"], "INFO", "outcome_recorded", "Verified outcome recorded and source feedback updated", json.dumps({"trace_id": outcome["trace_id"], "error_type": outcome["error_type"]})))
    return True

def get_source_stats() -> dict[str, dict[str, int]]:
    with transaction() as c:
        rows = c.execute("SELECT source, SUM(aligned) AS correct, COUNT(*)-SUM(aligned) AS incorrect FROM source_feedback GROUP BY source").fetchall()
    return {r["source"]: {"correct": int(r["correct"] or 0), "incorrect": int(r["incorrect"] or 0)} for r in rows}


def get_source_feedback_rows(limit: int = 200) -> list[dict[str, Any]]:
    with transaction() as c:
        rows = c.execute("SELECT trace_id,source,aligned,recorded_at FROM source_feedback ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def list_outcomes(limit: int = 200) -> list[dict[str, Any]]:
    with transaction() as c:
        rows = c.execute("SELECT trace_id,recorded_at,actual,correct,error_type FROM outcomes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def log_event(level: str, event_type: str, message: str, details: dict[str, Any] | None = None) -> None:
    from datetime import datetime, timezone
    with transaction() as c:
        c.execute("INSERT INTO operational_events(recorded_at,level,event_type,message,details_json) VALUES(?,?,?,?,?)",
                  (datetime.now(timezone.utc).isoformat(), level.upper(), event_type, message[:500], json.dumps(details or {})))


def list_events(limit: int = 100) -> list[dict[str, Any]]:
    with transaction() as c:
        rows = c.execute("SELECT recorded_at,level,event_type,message,details_json FROM operational_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "details": json.loads(r["details_json"])} for r in rows]


def get_metrics() -> dict[str, Any]:
    with transaction() as c:
        total = c.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
        reviews = c.execute("SELECT COUNT(*) FROM decisions WHERE decision='REVIEW'").fetchone()[0]
        feedback = c.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0]
        correct = c.execute("SELECT COUNT(*) FROM outcomes WHERE correct=1").fetchone()[0]
        fp = c.execute("SELECT COUNT(*) FROM outcomes WHERE error_type='FALSE_POSITIVE'").fetchone()[0]
        fn = c.execute("SELECT COUNT(*) FROM outcomes WHERE error_type='FALSE_NEGATIVE'").fetchone()[0]
        unresolved = c.execute("SELECT COUNT(*) FROM outcomes WHERE error_type='UNRESOLVED_REVIEW'").fetchone()[0]
        avg_latency = c.execute("SELECT AVG(latency_ms) FROM decisions").fetchone()[0]
    return {
        "total_decisions": total,
        "review_count": reviews,
        "review_rate": (reviews / total) if total else None,
        "feedback_count": feedback,
        "evaluated_accuracy": (correct / (feedback - unresolved)) if (feedback - unresolved) else None,
        "false_positives": fp,
        "false_negatives": fn,
        "unresolved_reviews": unresolved,
        "average_latency_ms": avg_latency,
    }


def health_check() -> dict[str, Any]:
    with transaction() as c:
        c.execute("SELECT 1").fetchone()
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    required = {"decisions", "outcomes", "source_feedback", "operational_events"}
    return {"status": "healthy" if required.issubset(tables) else "degraded", "database": str(DB_PATH),
            "tables_present": sorted(tables), "missing_tables": sorted(required - tables),
            "database_bytes": DB_PATH.stat().st_size if DB_PATH.exists() else 0}
