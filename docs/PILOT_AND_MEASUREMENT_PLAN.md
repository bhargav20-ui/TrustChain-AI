# Pilot and measurement plan

FlytBase's feedback called for a deployed system with real users, measurable outcomes, monitoring, failure recovery and documented operational lessons. This plan describes the evidence to collect next. It is not a claim that a pilot has already happened.

## Pilot scope

Start with a low-stakes, human-supervised workflow such as internal vendor-document completeness triage. Do not use the prototype to autonomously approve vendors, make employment decisions, or decide access to essential services. A reviewer must make the final decision.

## Before the pilot

- Name the workflow owner and one reviewer.
- Agree on the decision question, required evidence categories and review policy.
- Use a held-out labelled dataset that is separate from development examples.
- Define what counts as an actual outcome and who is authorized to verify it.
- Decide how to anonymize or minimize data and how long records are retained.
- Deploy behind authentication with persistent storage and a backup schedule.
- Rehearse database backup and restore.

## Metrics to capture

| Metric | Definition | Why it matters |
|---|---|---|
| Decision coverage | APPROVE + REJECT / all cases | Shows how often the engine abstains for review |
| Selective accuracy | Correct binary decisions / binary decisions | Measures decisions only where the engine did not abstain |
| False-positive rate | False approvals / actual rejects | Shows risky over-approval errors |
| False-negative rate | False rejections / actual approvals | Shows erroneous rejection behaviour |
| Review rate | REVIEW / all cases | Measures human workload |
| Evidence completeness | Cases with all required categories / all cases | Shows evidence availability |
| Conflict rate | Cases with detected conflicts / all cases | Shows conflicting-source frequency |
| Median / p95 latency | Time to generate a decision trace | Measures responsiveness |
| Failure rate | Failed requests / attempted requests | Operational reliability |
| Feedback completion | Decisions with verified outcome / decisions eligible for feedback | Tracks learning-loop coverage |
| Restore success | Successful restore drills / restore drills | Tests recoverability |

## Suggested pilot gates (set before collecting results)

These are proposed project targets, not measured results or universal industry standards:

- 100% of decisions produce a trace or a logged, diagnosable failure.
- 100% of binary decisions retain source provenance and policy version.
- No silent failure: errors appear in operational events.
- Duplicate outcome submissions do not double-count source feedback.
- A reviewer can inspect a conflict and missing-information reason without reading application source code.
- Report coverage and review rate beside accuracy; never present selective accuracy alone.

Set numerical accuracy and latency thresholds only after agreeing on the real use case and risk level.

## End-of-pilot report

Document participant count, number of cases, data source, label protocol, all metrics, examples of correct and incorrect decisions, review workload, failures, recovery steps, user feedback, data-retention actions and changes made. Include limitations and unresolved risks.
