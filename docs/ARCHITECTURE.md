# Architecture

```text
Evidence sources / user input / JSON import
                  |
                  v
       Validation + normalization
                  |
                  v
       Provenance-enriched evidence
                  |
        +---------+---------+
        |                   |
        v                   v
 Source feedback       Conflict detector
 posterior                 |
        |                   |
        +---------+---------+
                  v
       Explainable decision engine
       - weighted support / oppose
       - required evidence categories
       - source diversity and evidence volume
       - confidence heuristic
       - margin and high-impact gates
                  |
          +-------+-------+
          |               |
          v               v
      Decision         Human review
          |
          v
       Audit trace (JSON)
          |
          v
       SQLite store <------ verified outcome feedback
          |                         |
          v                         v
 Audit explorer / graph       Error attribution
 Monitoring page              Source feedback history
 Evaluation Lab                Future effective reliability
```

## Runtime components

- `app.py`: Streamlit user interface and workflows.
- `engine.py`: evidence validation, conflict flags, confidence scoring, decision gates, provenance hashes and outcome attribution.
- `storage.py`: SQLite persistence, outcomes, source feedback, event log and runtime metrics.
- `evaluation.py`: deterministic benchmark runner.
- `benchmarks/benchmark_cases.json`: synthetic test cases.
- `scripts/`: evaluation, health check and backup utilities.

## Trace integrity

The trace records a SHA-256 hash of normalized input plus policy. It also includes a hash over the completed trace payload before the hash field is attached. This is a tamper-evident reference for accidental-change detection, not a digital signature: the application does not currently manage signing keys or provide non-repudiation.

## Learning loop

For each completed decision, sources are scored for directional alignment with the independently recorded actual outcome. At most one observation per source per decision is recorded. If evidence from the same source is evenly split between support and oppose, the attribution is marked unknown and excluded from learning. A Beta(2,2) posterior mean is blended with the declared reliability (75% declared, 25% posterior) after at least one source observation exists.

This is a cautious feedback heuristic, not causal attribution and not a claim that a source caused the real-world outcome.


## Dynamic case entry
The Decision Studio starts with a blank case. The bundled vendor case and benchmark records are synthetic fixtures for repeatable demos only. Users can enter arbitrary case subjects, questions, evidence claims, source names/references, free-text categories, and configurable policy gates, or import a JSON case.

## Release gates and replay

Evidence severity adjusts directional weights. Critical opposition has an
independent review or veto gate, with mandatory high-impact review taking
precedence. Structured claim keys and lexical overlap identify opposing evidence
for inspection. They provide heuristic review signals.

Audit Explorer verifies input and full-trace digests for stored traces. Current
traces include the source statistics observed at decision time and can replay
the decision, confidence, graph and review gates after later feedback changes
source history. SHA-256 checks detect corruption. A database administrator with
write access could change the stored content and recompute its hashes.

SQLite records decision and event writes together. Outcome, source learning
and audit events are committed in one transaction. The unique outcome key makes
feedback retries idempotent. Backups use SQLite's online snapshot API.
