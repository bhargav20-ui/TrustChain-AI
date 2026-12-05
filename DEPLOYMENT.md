# Deploy TrustChain AI

Use a single instance with a persistent SQLite volume. The app has a shared audit
store, so restrict the service to trusted operators through an authenticated
HTTPS reverse proxy before exposing it on a network. Compose binds to loopback.

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f trustchain-ai
```

Open [http://localhost:8501](http://localhost:8501). The health check verifies the
Streamlit endpoint and the database schema. The container runs as UID 10001 and
the named volume preserves data across container replacement. Use
`docker compose down` to stop the app while preserving the volume.

For native development, install the pinned dependencies and run:

```bash
python -m pip install -r requirements.txt
python scripts/healthcheck.py --init
python -m streamlit run app.py --server.address=127.0.0.1
```

## Backup and restore

Export `TRUSTCHAIN_DB_PATH` in the shell running the native service and commands.
For Compose, run the backup command inside the container and target `/app/data`,
then securely copy the snapshot to encrypted storage outside the container and
volume. Verify the restore on a fresh path before redirecting production traffic.

```bash
python scripts/backup_db.py --output /secure/backups/trustchain.db
python scripts/backup_db.py --restore-from /secure/backups/trustchain.db --output /secure/restored/trustchain.db
TRUSTCHAIN_DB_PATH=/secure/restored/trustchain.db python scripts/healthcheck.py
```

The backup and restore commands verify SQLite integrity and foreign keys, and
refuse to overwrite existing files. Before switching databases, stop writers,
retain the previous database, and update the service environment. Restart,
verify readiness, open a saved trace in Audit Explorer, and check its feedback.

## Readiness checklist

- Build and boot the image on the target host and verify a healthy Compose status.
- Configure authenticated HTTPS and restrict access to the app and volume.
- Collect stdout and alert on health-check failures and workspace error events.
- Set a backup schedule, retention policy and recovery objectives.
- Verify restored audit and outcome records in a recovery drill.
- Evaluate representative, independently labeled pilot cases before live use.
- Add tenant authorization and shared database infrastructure before any multi-instance rollout.

See [the runbook](docs/RUNBOOK.md) for incident response and [the pilot plan](docs/PILOT_AND_MEASUREMENT_PLAN.md) for real-world measurement.
