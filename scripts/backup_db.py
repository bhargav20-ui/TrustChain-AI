"""Create a consistent SQLite backup using SQLite's backup API."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import storage

parser = argparse.ArgumentParser(description="Back up the TrustChain SQLite audit database")
parser.add_argument("--output", help="Backup path (default: backups/trustchain-<UTC timestamp>.db)")
args = parser.parse_args()
storage.init_db()
output = Path(args.output) if args.output else ROOT / "backups" / f"trustchain-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.db"
output.parent.mkdir(parents=True, exist_ok=True)
with storage.connect() as source, sqlite3.connect(output) as target:
    source.backup(target)
with sqlite3.connect(output) as check:
    result = check.execute("PRAGMA integrity_check").fetchone()[0]
if result != "ok":
    raise SystemExit(f"Backup integrity check failed: {result}")
print(f"Backup created and integrity-checked: {output}")
