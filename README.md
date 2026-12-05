# ⛓️ TrustChain AI — Self-Auditing Decision Engine

**SpectoV National Hackathon · SNH'26 · AI Track · SNH-AI-05**

TrustChain AI is an explainable, human-in-the-loop decision-support prototype. It records evidence provenance, flags potentially conflicting claims, identifies missing information, calculates an inspectable confidence heuristic, creates a machine-readable decision trace, and uses verified outcome feedback to update source reliability for future decisions.

This build also translates the FlytBase feedback discussed earlier into delivery priorities: deployment readiness, measurable evaluation, monitoring, failure recovery, and end-to-end operational ownership.

> **Honest status:** This repository contains a runnable application, tests, a synthetic benchmark, deployment assets and operational documentation. It does not mean the application has already been publicly deployed or tested with real customers. The bundled benchmark is synthetic. Do not present synthetic results as production validation.

## What is included

| Capability | What it does | Where to see it |
|---|---|---|
| Evidence register | Records claim, stance, category, source, source type, source reference, observation time, collection method and reliability | Decision Studio |
| Conflict detection | Flags opposing claims using shared claim keys and lexical overlap | Decision Studio + evidence graph |
| Missing-information checks | Checks required categories, counter-evidence, evidence volume and source diversity | Decision Studio + trace |
| Confidence system | Shows an explicit heuristic score and each component | Decision Studio + Method & Requirements |
| Evidence graph | Links evidence nodes to the decision and shows flagged conflict links | Decision Studio + Audit Explorer |
| Machine-readable trace | JSON containing evidence, policy, score breakdown, graph, limitations, performance and SHA-256 provenance hashes | Download trace |
| Persistent audit history | Stores decision traces and outcome history in SQLite | Audit Explorer |
| Outcome feedback | Compares predicted decision with a verified actual outcome | Outcome Learning |
| Error attribution | Records false positive, false negative or unresolved review | Outcome Learning |
| Future confidence update | Learns a cautious source-alignment posterior from recorded outcomes | Outcome Learning + next decision trace |
| Evaluation | Runs nine synthetic acceptance cases and reports decision coverage, selective accuracy, errors and latency | Evaluation Lab |
| Monitoring | Displays local metrics, database health and operational events | Monitoring |
| Operational ownership | CI workflow, backup utility, health check, runbook and incident template | `scripts/` + `docs/` |

## Use your own case (dynamic evidence register)

The Decision Studio opens with a **blank case** by default. The vendor rows visible in the sample are synthetic demo data, not fixed application records. To work with your own scenario:

1. Leave **Load a synthetic demo case** switched off.
2. Enter a subject/case ID and the decision question.
3. In Evidence register, click the add-row control in the table and add as many evidence records as needed. You can edit cells or delete rows. `category` is free text; it is not limited to vendor/identity/compliance labels.
4. For every row, provide a unique evidence ID, a factual claim, stance (`support`, `oppose`, or `neutral`), category, source, source type, reference/locator, reliability from 0 to 1, and observation/collection details where available.
5. Expand **Decision policy and review gates**. Set the threshold, minimum confidence, margin, minimum evidence count, counter-evidence rule, required categories minimum directional sources, critical-evidence policy and high-impact review flag for your use case. Required categories are comma-separated and must match the category labels used in the evidence table. Leave them blank if no category is mandatory.
6. Select **Evaluate and save audit trace**. Inspect the decision, reasons for human review, evidence graph and JSON trace. The trace is stored in the local SQLite audit store.
7. Later, use **Outcome Learning** to record an independently verified outcome. Use **Audit Explorer** to revisit the trace and **Monitoring** to inspect local health and events.

You can also import a JSON case or download `trustchain-case-template.json` from the Decision Studio to prepare one outside the app. Switch on the synthetic sample toggle whenever you want to restore the vendor walkthrough. The sample and benchmark cases are intentionally hard-coded fixtures for repeatable demonstrations; they do not constrain the cases you can enter in Decision Studio.

**Important:** the decision labels and stance options are fixed by this prototype's decision model. The evidence content, source names, source references, categories, case subject, question and policy settings are user-provided. The default policy values are starting points and should be configured for the use case; they are not universal rules.

## Critical release blockers

Set **Severity** to low, medium, high or critical in the evidence register.
Opposing critical evidence triggers **Review** by default even when the score
is high and the conflict count is zero. The trace lists the evidence IDs and
the configured gate. **Veto** rejects when a critical opposing item is present.
The separate high-impact policy takes precedence and requires review.
The engine also recognizes the reported legacy release-blocker wording when
severity is omitted. Use an explicit severity for other wording.

Use the same optional **Claim key** on opposing rows about the same assertion.
The graph shows those flags alongside potential lexical conflicts. Severity
multiplies decision weights by 0.5, 1, 1.5 or 2 respectively. The audit stores
both the raw reliability and the weight applied to every record.

## Quick start (Windows / macOS / Linux)

Python 3.10+ is required. Python 3.11 is the recommended deployment version.

```bash
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Install dependencies and verify the build:

```bash
python -m pip install -r requirements.txt
python -m compileall -q .
python -m pytest -q
python scripts/run_evaluation.py
```

Start the application:

```bash
streamlit run app.py
```

Open the local address printed by Streamlit (normally `http://localhost:8501`).

## Recommended 4–5 minute demonstration

1. **Clean approval:** switch on “Load a synthetic demo case”, evaluate it and inspect the confidence components and provenance register.
2. **Conflict:** add an opposing evidence row with a claim about the same compliance issue. Show the conflict flag and `REVIEW` gate.
3. **Missing evidence:** remove the financial category and evaluate again. Show the missing-information reason.
4. **Audit trace:** open the JSON trace and identify the evidence IDs, sources, policy, score components, graph and SHA-256 input hash.
5. **Outcome learning:** record an independently verified actual outcome for a saved decision. Show the error type and source attribution.
6. **Future confidence:** create another decision using the same source and inspect its declared, learned and effective reliability fields.
7. **Operational proof:** run the synthetic Evaluation Lab, then open Monitoring to show local runtime metrics and operational events.

Use only synthetic or appropriately anonymized evidence in a public demo. Explain the limitations rather than claiming the heuristic is an LLM or a calibrated probability.

## Architecture at a glance

```text
Evidence entry / JSON import
           |
           v
  Validation + provenance
           |
      +----+----+
      |         |
      v         v
Source feedback  Conflict detector
      |         |
      +----+----+
           v
 Explainable decision engine
   - weighted support / oppose
   - evidence coverage and source diversity
   - required category checks
   - confidence and margin gates
   - human review gates
           |
           v
    Decision trace (JSON)
           |
           v
    SQLite audit history <---- verified outcomes
           |                         |
           v                         v
Audit Explorer / Monitoring    Error attribution
Evaluation Lab                 Source feedback posterior
```

Detailed design: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Confidence method

The confidence score is a transparent heuristic from 0 to 99:

\[
C = 100(0.25K + 0.30M + 0.20R + 0.15V + 0.10D) - P_c - P_m
\]

Where:

- `K`: directional evidence coverage.
- `M`: absolute decision margin between weighted support and opposition.
- `R`: average effective reliability of directional evidence.
- `V`: evidence-volume factor.
- `D`: source-diversity factor.
- `P_c`: conflict penalty.
- `P_m`: missing-category / thin-evidence penalty.

A separate decision gate checks the confidence minimum, decision margin, evidence category requirements, counter-evidence, conflicts and high-impact flag. Any review gate produces `REVIEW`.

**This score is not a calibrated probability.** The formula is deliberately exposed so judges can inspect and reproduce it.

## Outcome learning

After a reviewer records the actual outcome, TrustChain labels the decision as:

- `NONE`: predicted approve/reject matched the recorded outcome.
- `FALSE_POSITIVE`: predicted `APPROVE`, actual `REJECT`.
- `FALSE_NEGATIVE`: predicted `REJECT`, actual `APPROVE`.
- `UNRESOLVED_REVIEW`: the engine abstained with `REVIEW`; this is not counted as a binary false positive or false negative.

For each source, TrustChain records at most one directional-alignment observation per decision. Mixed support/oppose evidence from the same source is excluded from learning when the source-level label is tied. The posterior uses a Beta(2,2) prior. Once feedback exists, the later effective reliability is:

\[
R_{effective}=0.75R_{declared}+0.25R_{posterior}
\]

This measures alignment with recorded outcomes; it does not prove that a source caused an outcome or that the source is objectively truthful. Duplicate feedback for a trace is blocked by a database uniqueness constraint.

## FlytBase feedback: what the project now includes

The feedback shared in the earlier conversation recognised strengths around delegated tools, retrieval, memory, review steps and human approval. It also called for stronger evidence of deployment, measurable outcomes, monitoring, failure recovery/ownership at scale, and systems grounded in shipped use cases and users.

This package includes the supporting mechanisms:

- **Deployment readiness:** Dockerfile, Docker Compose and Streamlit Cloud instructions.
- **Measurable outcomes:** repeatable benchmark with coverage and selective accuracy shown separately.
- **Monitoring:** local operational event log, database health and runtime metrics.
- **Failure recovery:** validation, fail-closed review gates, idempotent feedback, integrity check and backup utility.
- **Ownership evidence:** runbook, CI test workflow, pilot plan and incident report template.

Still to be done by the project owner: deploy it, test it in a fresh session, conduct a real supervised pilot, gather representative evaluation results, rehearse restore, and document actual operational lessons. The included tools do not claim those steps have already happened. See [`docs/FLYTBASE_FEEDBACK_ALIGNMENT.md`](docs/FLYTBASE_FEEDBACK_ALIGNMENT.md) and [`docs/PILOT_AND_MEASUREMENT_PLAN.md`](docs/PILOT_AND_MEASUREMENT_PLAN.md).

## Deployment options

### Docker (recommended for a repeatable demo)

```bash
docker compose up --build
```

Open `http://localhost:8501`. Compose mounts a persistent named volume for the SQLite database.

### Streamlit Community Cloud

1. Push this project folder to a GitHub repository.
2. Create a Streamlit app from that repository.
3. Set the main file to `app.py`.
4. Deploy and test the URL in a private/incognito browser session.
5. **Important:** confirm database persistence. Hosted local filesystems may be ephemeral; use a persistent mounted volume or managed database if records must survive restarts.

### Database configuration

By default, SQLite is stored at `data/trustchain.db`. Set `TRUSTCHAIN_DB_PATH` to a persistent path for deployment. SQLite is suitable for a single-instance demo; multi-instance or multi-user production should migrate to managed PostgreSQL and add authentication, authorization, encryption, backups, retention and access logging.

Detailed steps: [`docs/RUNBOOK.md`](docs/RUNBOOK.md).

## Benchmark and test results

Run:

```bash
python -m pytest -q
python scripts/run_evaluation.py
```

The benchmark has nine synthetic cases covering clear decisions, conflict, missing categories, insufficient evidence low margin and the release blocker. The report is saved to `data/benchmark_report.json`.

Always report:

- **Decision coverage:** share of cases receiving a binary decision.
- **Selective accuracy:** accuracy among binary decisions only.
- False-positive and false-negative counts.
- Review count and latency.

A high selective accuracy with low coverage can simply mean the system abstains on many cases. Never present selective accuracy by itself. Synthetic benchmark data is not evidence of production accuracy.

## Repository layout

```text
trustchain-ai-v2/
├── app.py
├── engine.py
├── storage.py
├── evaluation.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── benchmarks/benchmark_cases.json
├── data/sample_case.json
├── data/benchmark_report.json
├── scripts/
│   ├── run_evaluation.py
│   ├── healthcheck.py
│   └── backup_db.py
├── tests/
│   ├── test_engine.py
│   └── test_storage.py
├── docs/
│   ├── ARCHITECTURE.md
│   ├── SPECTOV_ACCEPTANCE_MAPPING.md
│   ├── FLYTBASE_FEEDBACK_ALIGNMENT.md
│   ├── PILOT_AND_MEASUREMENT_PLAN.md
│   ├── RUNBOOK.md
│   ├── INCIDENT_REPORT_TEMPLATE.md
│   └── TEST_REPORT.md
└── .github/workflows/tests.yml
```

## Known limitations and next engineering steps

1. Replace lexical Jaccard conflict flags with a validated semantic contradiction detector, while keeping a human review gate.
2. Validate the confidence score on a representative labelled dataset and calibrate it before interpreting it probabilistically.
3. Add authentication, role-based access, managed PostgreSQL, encryption, retention and backup monitoring before sensitive multi-user use.
4. Add alerting and operational dashboards for a deployed environment; the current Monitoring page shows local recorded events and metrics only.
5. Run a supervised pilot and document actual users, failure cases, outcomes, recovery and lessons.

## Transparency note

The decision engine in this build is deterministic Python logic. It does not call Gemini, an LLM, or an external evidence API. Sample data is synthetic. Do not claim autonomous intelligence, semantic contradiction understanding, production deployment, real-user validation or calibrated confidence unless those capabilities are subsequently implemented and evidenced.
# TrustChain-AI
