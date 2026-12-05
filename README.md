# TrustChain AI

TrustChain AI evaluates a decision using evidence and policy, saves the reasoning
as a machine-readable trace, and uses verified outcomes to adjust later
confidence scores.

## Run

Use Python 3.11 or newer.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open http://localhost:8501. SQLite stores decisions and outcomes locally in
`data/trustchain.sqlite3`. Set `TRUSTCHAIN_DB` to choose a different path.

## Workflow

1. Enter a case and add supporting, opposing or neutral evidence. Record a
   source and reference for each claim. Use a common topic for claims about
   the same issue.
2. Set the required categories and minimums, then evaluate the case. Inspect
   the score, evidence graph, missing categories, blockers and review reasons.
3. In **Audit and outcomes**, replay a saved trace or download its JSON.
4. Record an independently verified outcome and its reference. Inspect the
   predicted and actual labels, false approvals or rejections, and source
   alignment. Evaluate another case to see the updated reliability.

The software release example includes an unresolved production blocker.
Critical opposing evidence requires **REVIEW**, even when the overall vote
favors approval and no shared-topic conflicts are present.

## Decision, trace and feedback

- `engine.py` takes structured evidence and computes severity-weighted support
  and opposition. The confidence score combines the directional margin with
  average effective reliability.
- Shared-topic opposing assessments are flagged for inspection. Topic matching
  uses user-supplied labels. Confidence is heuristic and has no probability
  calibration.
- Every decision stores the normalized inputs, history snapshot, scores,
  policy gates, graph, tentative prediction and checksum. The saved decision
  can be replayed using the original snapshot.
- `store.py` records a single verified outcome per case and updates source
  history in the same SQLite transaction. Attribution measures directional
  alignment with the outcome. It cannot establish which evidence caused it.
  Each source starts at its declared reliability, with four prior observations
  of weight, then incorporates verified source-alignment history.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```
