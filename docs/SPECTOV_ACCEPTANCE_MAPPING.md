# SpectoV SNH-AI-05 acceptance mapping

This checklist is based on the TrustChain AI problem statement supplied by the participant.

| SpectoV expectation | Where to demonstrate it |
|---|---|
| Evidence used in each decision | Decision Studio → Provenance register; JSON trace `evidence` |
| Provenance / source trail | Source name, source type, reference, observed time, collection method, declared reliability |
| Conflicting evidence | Decision Studio conflict flags; red dashed edge in evidence graph; `conflicts` in JSON |
| Confidence system | Visible confidence score and `score_components`; method in Method & Requirements |
| Missing information | Required categories, support/counter-evidence, evidence count and independent-source checks |
| Evidence graph | Evidence-to-decision graph plus conflict edges |
| Machine-readable decision trace | Downloadable JSON with policy, evidence, graph, score details, hashes and limitations |
| Audit trail | SQLite decisions and outcome history; Audit Explorer |
| Outcome feedback | Outcome Learning page, actual outcome and verification source |
| Future confidence updates | Beta(2,2) source-alignment posterior blended into later effective reliability |
| Error attribution | FALSE_POSITIVE, FALSE_NEGATIVE or UNRESOLVED_REVIEW plus source-direction attribution |

## Required live demo sequence

1. Evaluate a clean approval case; inspect evidence sources, confidence components and JSON trace.
2. Evaluate a clear rejection case.
3. Add opposing claims about the same subject and show that a conflict forces `REVIEW`.
4. Remove a required evidence category and show the missing-information warning.
5. Record a verified outcome for a saved decision; show the error label and source feedback.
6. Re-evaluate with the learned source statistics and show the effective reliability fields.
7. Open Monitoring and Evaluation Lab to show the operational event log, local metrics and benchmark report.

## Boundaries to state in the presentation

- Conflict detection is a lexical overlap heuristic, not semantic contradiction reasoning.
- Confidence is an explicitly defined heuristic score, not a calibrated probability.
- The benchmark data is synthetic, not a customer dataset.
- The current application is a decision-support prototype; a human owns high-impact decisions.
