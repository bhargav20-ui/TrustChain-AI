# Deployment quick guide

## Option A — Docker Compose

Prerequisite: Docker Desktop / Docker Engine.

```bash
docker compose up --build
```

Open `http://localhost:8501`. The `trustchain-data` named volume preserves the SQLite database across container recreation.

To stop:

```bash
docker compose down
```

Do not add `-v` unless intentionally deleting the persistent database volume.

## Option B — Local Streamlit

```bash
python -m venv .venv
# activate the environment, then:
python -m pip install -r requirements.txt
python -m pytest -q
streamlit run app.py
```

## Option C — Streamlit Community Cloud

1. Push the project to a GitHub repository.
2. Create a Streamlit app from the repository.
3. Main file path: `app.py`.
4. Deploy and verify in a private browser session.
5. Verify whether local SQLite persists across restarts. If not, move to persistent storage before using it for a continuing pilot.

## Production-readiness gap

This is not a hardened multi-user production service yet. Before real operational data: add authentication and authorization, managed PostgreSQL, encryption, backups and restore drills, retention controls, security review, alerting and privacy review. A single local SQLite file is for a demo or carefully controlled single-instance pilot only.
