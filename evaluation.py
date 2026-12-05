"""Offline benchmark runner for the bundled synthetic challenge dataset."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from engine import evaluate_decision

ROOT = Path(__file__).resolve().parent


def load_cases(path: str | Path | None = None) -> list[dict[str, Any]]:
    file_path = Path(path) if path else ROOT / "benchmarks" / "benchmark_cases.json"
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("Benchmark file must contain a non-empty JSON array")
    return data


def _safe_div(n: float, d: float) -> float | None:
    return n / d if d else None


def run_benchmark(cases: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    cases = cases if cases is not None else load_cases()
    rows = []
    for case in cases:
        trace = evaluate_decision(
            case["subject"], case["question"], case["evidence"],
            case.get("policy", {}), actor="benchmark_runner",
        )
        expected = case["expected_outcome"]
        predicted = trace["decision"]
        rows.append({
            "case_id": case["case_id"], "expected": expected, "predicted": predicted,
            "confidence": trace["confidence"], "correct": predicted == expected if predicted != "REVIEW" else None,
            "review": predicted == "REVIEW", "review_reasons": trace["review_reasons"],
            "latency_ms": trace["performance"]["evaluation_latency_ms"],
        })
    decided = [r for r in rows if r["predicted"] in {"APPROVE", "REJECT"}]
    tp = sum(r["predicted"] == "APPROVE" and r["expected"] == "APPROVE" for r in decided)
    tn = sum(r["predicted"] == "REJECT" and r["expected"] == "REJECT" for r in decided)
    fp = sum(r["predicted"] == "APPROVE" and r["expected"] == "REJECT" for r in decided)
    fn = sum(r["predicted"] == "REJECT" and r["expected"] == "APPROVE" for r in decided)
    total = len(rows)
    return {
        "benchmark_name": "TrustChain AI synthetic acceptance benchmark",
        "dataset_type": "synthetic demonstration data; not a real-world validation set",
        "case_count": total,
        "decided_count": len(decided),
        "review_count": total - len(decided),
        "decision_coverage": _safe_div(len(decided), total),
        "selective_accuracy": _safe_div(tp + tn, len(decided)),
        "precision_approve": _safe_div(tp, tp + fp),
        "recall_approve": _safe_div(tp, tp + fn),
        "true_approve": tp, "true_reject": tn, "false_positive": fp, "false_negative": fn,
        "mean_latency_ms": sum(r["latency_ms"] for r in rows) / max(1, total),
        "results": rows,
        "interpretation": "Accuracy is calculated only for non-REVIEW decisions. Decision coverage is reported separately so abstentions are not hidden.",
    }
