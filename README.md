# TrustChain AI

TrustChain AI is a self-auditing decision engine. It evaluates structured evidence against a policy, returns **APPROVE**, **REJECT**, or **REVIEW**, and records how it reached that result. Verified outcomes update source reliability for future decisions.

## Quick start

Requires Python 3.11 or newer. Run from the project directory:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open [localhost:8501](http://localhost:8501). SQLite stores decisions and outcomes in `data/trustchain.sqlite3`. Set `TRUSTCHAIN_DB` to override the database path.

## Try the release-blocker example

1. In **Decision studio**, select **Load software release example** and click **Evaluate and save**.
2. The result is **REVIEW**. Integration tests and a rollback drill support releasing, but an unresolved production blocker requires human review. Inspect the blocker, its source reference, and the evidence graph.
3. In **Audit and outcomes**, select the saved case. Click **Replay decision** to check the saved assessment or **Download audit trace** to inspect its JSON.
4. Record a verified outcome and its reference. The app compares the actual outcome with the engine’s tentative prediction and records which sources aligned with the result.

For a new case, enter evidence with a claim, topic, category, stance, severity, source, reference, and initial reliability. Use a shared topic for opposing claims about the same issue. Set required categories and evaluation thresholds under **Decision policy**.

## How it works

| Stage | What TrustChain records or checks |
| --- | --- |
| Evidence | Source and reference for each claim, with declared and effective reliability. |
| Decision | Severity-weighted support and opposition, same-topic conflicts, missing required categories, confidence, and policy gates. Critical opposition triggers **REVIEW**. |
| Audit | A JSON trace with normalized evidence, scores, review reasons, an evidence graph, source history at decision time, and a checksum. |
| Outcome | A comparison of the tentative prediction with the verified result, including false approvals or rejections where applicable. Source alignment updates future reliability and can change later confidence scores. |

Confidence combines the decision margin with the average effective reliability of directional evidence. It is a heuristic score. Conflict detection depends on the topics supplied with the evidence, and outcome attribution measures directional agreement rather than causation.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests cover approval, rejection, conflict and missing evidence, critical blockers, duplicate evidence and outcomes, trace integrity, replay, and feedback learning.

## Isolated public demos

Set TRUSTCHAIN_DEMO=1 to keep cases and outcome feedback in a temporary SQLite database per Streamlit session. Use synthetic records only. A reload may start a new session. Local installs retain the existing persistent database by default.
