from __future__ import annotations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation import run_benchmark

output = ROOT / "data" / "benchmark_report.json"
report = run_benchmark()
output.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(f"Benchmark: {report['benchmark_name']}")
print(f"Cases: {report['case_count']} | Decided: {report['decided_count']} | Review: {report['review_count']}")
print(f"Decision coverage: {report['decision_coverage']:.1%}" if report['decision_coverage'] is not None else "Decision coverage: n/a")
print(f"Selective accuracy: {report['selective_accuracy']:.1%}" if report['selective_accuracy'] is not None else "Selective accuracy: n/a")
print(f"Mean latency: {report['mean_latency_ms']:.3f} ms")
print(f"Report written to {output.relative_to(ROOT)}")
