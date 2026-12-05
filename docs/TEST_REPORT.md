# Verification report

Verified in the development workspace with Python 3.12 and the direct dependency versions in `requirements.txt`.

| Check | Result |
|---|---|
| `python -m pytest -q` | 43 passed. One AnyIO plugin deprecation warning. |
| `python -m compileall -q .` | Passed |
| Streamlit AppTest | Six screens, saved sample, release blocker and audit replay |
| Streamlit native HTTP smoke test | HTTP 200 and healthy SQLite schema |
| Database recovery | Fault injection rolls back feedback and source updates. Retry learns once. Verified backup and restore preserve trace and feedback. |
| Docker and public hosting | Docker engine and an authorized Python host were unavailable in this workspace. |

Regenerate the [benchmark report](../data/benchmark_report.json) with
`python scripts/run_evaluation.py`. Nine synthetic cases yielded 100% three-label
decision accuracy, 100% selective accuracy, 100% approve precision and recall,
44.4% coverage, 55.6% review, zero false approvals and zero false rejections.
Mean evaluation latency was approximately 0.148 ms in this run. Timing measures
the engine in process and varies with hardware and load. The fixture labels
test policy behavior. Real-world accuracy, adoption and operational reliability
require a representative pilot.
