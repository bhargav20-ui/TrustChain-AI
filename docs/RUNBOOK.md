# Operator runbook

## Start locally

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python scripts/run_evaluation.py
streamlit run app.py
```

## Health checks

```bash
python scripts/healthcheck.py
python - <<'PY'
import sqlite3
with sqlite3.connect('data/trustchain.db') as db:
    print(db.execute('PRAGMA integrity_check').fetchone()[0])
PY
```

The UI also has a Monitoring page with the database health summary, saved-decision counts, review rate, feedback totals, average engine latency and operational events.

## Back up the audit database

```bash
python scripts/backup_db.py
# Optional explicit destination:
python scripts/backup_db.py --output backups/pre-submission.db
```

A successful backup script run also performs `PRAGMA integrity_check` on the copied database. Keep backups outside the running container or mounted volume.

## Restore drill

1. Stop the application to avoid concurrent writes.
2. Copy the chosen verified backup to a new database path.
3. Set `TRUSTCHAIN_DB_PATH` to the restored path.
4. Run `python scripts/healthcheck.py` and `PRAGMA integrity_check`.
5. Start the application and inspect a known audit trace and outcome record.
6. Record the restore date, backup source, checks and result in the pilot log.

Do not overwrite the only copy of an audit database during a restore drill.

## Failure handling

| Symptom | Immediate action | Recovery / evidence to record |
|---|---|---|
| Validation error | Correct missing source, invalid stance or reliability | Keep the error event; do not bypass validation |
| Conflict or missing category | Leave decision as REVIEW | Obtain independent evidence and create a new trace; do not edit an old trace |
| SQLite locked | Stop concurrent writers; verify a single app instance | Restart after checking database health; consider PostgreSQL for multi-instance usage |
| Database integrity warning | Stop writes and preserve a copy | Restore a verified backup to a separate path and record the drill |
| Duplicate outcome submission | Check existing outcome record | The app blocks duplicate feedback; do not manually insert another label |
| Incorrect source feedback | Preserve original record; document correction | This prototype has no feedback-reversal UI; corrections require a controlled database migration or a new reviewed version |
| App deployment restart lost data | Check whether persistent storage was mounted | Restore the database backup; configure a persistent volume or managed database |

## Operational cautions

- Do not put production credentials or sensitive personal information in demo evidence.
- Do not expose the SQLite database file publicly.
- Streamlit's local filesystem may be ephemeral in hosted environments; mount persistent storage or migrate to managed PostgreSQL before real multi-user operation.
- Add authentication and role-based access before handling non-public cases.
- Collect only the minimum data needed and define retention before a real pilot.
