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
        if expected not in {"APPROVE", "REJECT", "REVIEW"}:
            raise ValueError("Expected decision must be APPROVE, REJECT, or REVIEW")
        predicted = trace["decision"]
        rows.append({
            "case_id": case["case_id"], "expected": expected, "predicted": predicted,
            "confidence": trace["confidence"], "correct": predicted == expected,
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
        "decision_accuracy": _safe_div(sum(r["correct"] for r in rows), total),
        "review_rate": _safe_div(total - len(decided), total),
        "unexpected_finalizations": sum(r["expected"] == "REVIEW" for r in decided),
        "decision_coverage": _safe_div(len(decided), total),
        "selective_accuracy": _safe_div(tp + tn, len(decided)),
        "precision_approve": _safe_div(tp, sum(r["predicted"] == "APPROVE" for r in rows)),
        "recall_approve": _safe_div(tp, sum(r["expected"] == "APPROVE" for r in rows)),
        "true_approve": tp, "true_reject": tn, "false_positive": fp, "false_negative": fn,
        "mean_latency_ms": sum(r["latency_ms"] for r in rows) / max(1, total),
        "results": rows,
        "interpretation": "Decision accuracy matches all three policy labels. Selective accuracy measures correct decisions among finalized cases. Approve recall includes abstentions on expected approvals.",
    }
