"""Report database readiness and optionally verify the Streamlit HTTP process."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import storage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true", help="Initialize the DB before checking readiness")
    parser.add_argument("--http", action="store_true", help="Check the local Streamlit health route")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()
    try:
        if args.init:
            storage.init_db()
        if not storage.DB_PATH.is_file():
            raise FileNotFoundError("Database not initialized")
        result = storage.health_check()
        if args.http:
            with urlopen(f"http://127.0.0.1:{args.port}/_stcore/health", timeout=3) as response:
                result["http_status"] = response.status
        print(json.dumps(result))
        return 0 if result["status"] == "healthy" else 1
    except (OSError, sqlite3.Error) as exc:
        print(json.dumps({"status": "unavailable", "error_type": type(exc).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
