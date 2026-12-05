# TrustChain AI

**Evidence-driven decisions with a replayable audit trail.**
SpectoV National Hackathon 2026 · Artificial Intelligence · SNH-AI-05

TrustChain AI evaluates a case against a configurable policy. It shows which
evidence influenced the decision, where it came from, what information is
missing, and why a human must intervene. Verified outcomes update source
reliability for later cases.

## Run locally

Use Python 3.11 or 3.12. Create a virtual environment with
`python -m venv .venv` and activate it
(`source .venv/bin/activate` on macOS/Linux or
` .venv\Scripts\Activate.ps1` in PowerShell).

```bash
python -m pip install -r requirements.txt
python scripts/healthcheck.py --init
python -m streamlit run app.py --server.address=127.0.0.1
```

Open [localhost:8501](http://localhost:8501). The database defaults to
`data/trustchain.db`. Set `TRUSTCHAIN_DB_PATH` to use a different location.
The public demo hosting and container runtime status are documented in
[Deployment](DEPLOYMENT.md) and the [verification report](docs/TEST_REPORT.md).

## Try the release-blocker case

1. Open **Decision Studio** and enable **Load a synthetic demo case**.
2. Select **Software release blocker** and choose **Evaluate and save audit trace**.
3. Inspect **REVIEW**, the high confidence score, zero conflict flags and the
   review reason naming `BLOCKER-QA`.
4. Open the saved decision in **Audit Explorer** and select **Replay saved decision**.
   Download the JSON trace to inspect the policy, evidence and recorded source history.

To evaluate your own case, start with a blank register or use **Import your
own JSON case**. The downloadable template shows the case format. Enter
claims, stance, severity, source and provenance, then configure required
categories, decision thresholds and review gates. Categories and source names
are free text. The editor accepts up to 100 evidence items per case.

## Workspace

| Module | What to show |
|---|---|
| Decision Studio | Evidence provenance, severity, confidence, conflict flags, missing information and evidence graph |
| Audit Explorer | Saved traces, SHA-256 integrity verification, replay and JSON export |
| Outcome Learning | Verified outcome, predicted-versus-actual comparison, error attribution and source updates |
| Evaluation Lab | Synthetic cases, coverage, selective accuracy, errors and engine latency |
| Monitoring | SQLite readiness, operational events, review rate and feedback history |
| Method & Requirements | Decision rules, confidence formula and SpectoV requirement mapping |

The [judge walkthrough](docs/SPECTOV_DEMO.md) covers the complete demo.

## Decision model

The Python engine normalizes evidence and weights each item by effective source
reliability and severity. Opposing assertions with a shared claim key or
sufficient token overlap produce potential conflict flags. Evidence coverage,
margin, required categories, source diversity and confidence determine which
cases need review.

| Policy | Effect |
|---|---|
| Review (default) | Critical opposition requires human verification, even with strong supporting evidence. |
| Veto | Critical opposition triggers rejection. |
| High-impact review | Requires human review and takes precedence over veto. |

The legacy release-blocker phrase has an explicit recognition rule. Use
**Critical** severity to identify blockers expressed in other wording. The
confidence score is a heuristic. Source learning measures directional alignment
with verified outcomes rather than the truth of individual claims.

Streamlit and Plotly render the UI. The deterministic engine writes decisions
and graphs to SQLite, which also stores verified outcomes and operational events.
Each current trace saves the source history used in the original evaluation.
See [Architecture](docs/ARCHITECTURE.md) for the scoring and persistence details.

## Tests and evaluation

```bash
python -m pytest -q
python scripts/run_evaluation.py
```

The [bundled benchmark](data/benchmark_report.json) covers nine synthetic
cases. The recorded run matched all nine policy labels, finalized four cases
(44.4% coverage), sent five for review (55.6%) and recorded zero false approvals
or false rejections. These fixtures measure policy behavior. The
[pilot measurement plan](docs/PILOT_AND_MEASUREMENT_PLAN.md) outlines how to
measure performance with representative cases.

## Deployment and operations

```bash
docker compose up -d --build
docker compose ps
```

Compose binds to localhost and stores SQLite in a persistent volume.
The service is designed for a controlled single instance. Shared use requires
authenticated HTTPS and restricted data access. See the [deployment guide](DEPLOYMENT.md)
for host setup, backup and recovery, and the [runbook](docs/RUNBOOK.md) for
monitoring and incident response.
