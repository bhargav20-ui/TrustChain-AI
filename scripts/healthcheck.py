from __future__ import annotations
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import storage
storage.init_db()
result = storage.health_check()
print(result)
raise SystemExit(0 if result["status"] == "healthy" else 1)
