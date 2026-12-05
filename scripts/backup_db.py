"""Create or restore a verified SQLite snapshot at a fresh destination."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import storage


def snapshot(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(descriptor)
    try:
        uri = source.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as original, closing(sqlite3.connect(destination)) as copy:
            original.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Snapshot failed SQLite integrity check")
            if copy.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Snapshot contains broken foreign keys")
    except BaseException:
        destination.unlink()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Fresh destination path")
    parser.add_argument("--restore-from", type=Path, help="Verified backup to restore")
    args = parser.parse_args()
    if args.restore_from and not args.output:
        parser.error("--restore-from requires --output")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = args.output or ROOT / "backups" / f"trustchain-{timestamp}.db"
    snapshot(args.restore_from or storage.DB_PATH, destination)
    print(f"Verified SQLite snapshot written to {destination}")


if __name__ == "__main__":
    main()
