"""SQLite storage and atomic feedback recording."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from engine import compare, create_trace, verify


session_db = ContextVar("session_db", default=None)


@contextmanager
def connect():
    path = session_db.get() or Path(os.environ.get("TRUSTCHAIN_DB", "data/trustchain.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS cases (
                id TEXT PRIMARY KEY, subject TEXT NOT NULL, trace TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS outcomes (
                case_id TEXT PRIMARY KEY REFERENCES cases(id), feedback TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS observations (
                case_id TEXT REFERENCES outcomes(case_id), source TEXT NOT NULL,
                aligned INTEGER CHECK (aligned IN (0, 1)), PRIMARY KEY (case_id, source)
            );
        """)


def assess_and_save(case):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        history = {r["source"]: (r["aligned"], r["total"]) for r in db.execute(
            "SELECT source, SUM(aligned) AS aligned, COUNT(*) AS total FROM observations GROUP BY source"
        )}
        trace = create_trace(case, history)
        db.execute("INSERT INTO cases (id, subject, trace) VALUES (?, ?, ?)",
                   (trace["id"], trace["case"]["subject"], json.dumps(trace)))
    return trace


def cases():
    with connect() as db:
        return [dict(row) for row in db.execute(
            """SELECT cases.id, subject, cases.created_at, outcomes.case_id IS NOT NULL AS reviewed
               FROM cases LEFT JOIN outcomes ON cases.id = outcomes.case_id
               ORDER BY cases.rowid DESC LIMIT 200"""
        )]


def read(case_id):
    with connect() as db:
        row = db.execute("""SELECT trace, feedback FROM cases
                            LEFT JOIN outcomes ON cases.id = outcomes.case_id
                            WHERE cases.id = ?""", (case_id,)).fetchone()
    if not row:
        raise ValueError("Decision trace not found.")
    trace = json.loads(row["trace"])
    if not verify(trace):
        raise ValueError("Trace checksum mismatch.")
    return trace, json.loads(row["feedback"]) if row["feedback"] else None


def record_outcome(case_id, actual, reference):
    trace, _ = read(case_id)
    feedback = compare(trace, actual, reference)
    with connect() as db:
        inserted = db.execute(
            "INSERT INTO outcomes (case_id, feedback) VALUES (?, ?) ON CONFLICT(case_id) DO NOTHING",
            (case_id, json.dumps(feedback)),
        )
        if not inserted.rowcount:
            raise ValueError("This case already has a verified outcome.")
        db.executemany("INSERT INTO observations VALUES (?, ?, ?)",
                       [(case_id, source, aligned) for source, aligned in feedback["source_alignment"].items()])
    return feedback
