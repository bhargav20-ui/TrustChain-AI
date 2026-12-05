"""TrustChain AI decision engine.

Explainable, deterministic decision-support baseline for SNH-AI-05.
No LLM is required. Every score and rule is recorded in the output trace.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from time import perf_counter
from typing import Any
from copy import deepcopy
from uuid import uuid4
import json
import re

ENGINE_VERSION = "2.1.0"
SEVERITY_WEIGHTS = {"low": 0.5, "medium": 1.0, "high": 1.5, "critical": 2.0}
CRITICAL_POLICIES = ("review", "veto")
LEGACY_BLOCKER = re.compile(r"\bunresolved critical production[- ]blocking defect exists\b", re.I)
VALID_STANCES = {"support", "oppose", "neutral"}
VALID_DECISIONS = {"APPROVE", "REJECT", "REVIEW"}
DEFAULT_REQUIRED_CATEGORIES = ["identity", "compliance", "financial"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def _tokens(text: str) -> set[str]:
    stop = {"the", "and", "for", "with", "from", "has", "have", "was", "were", "are", "this", "that", "into", "over", "under", "not", "all"}
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stop}


def normalize_evidence(item: dict[str, Any], index: int = 0) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError(f"Evidence {index + 1}: each evidence item must be an object")
    claim = item.get("claim")
    source = item.get("source")
    claim = claim.strip() if isinstance(claim, str) else ""
    source = source.strip() if isinstance(source, str) else ""
    if len(claim) > 4000 or len(source) > 200:
        raise ValueError(f"Evidence {index + 1}: claim or source exceeds its length limit")
    stance = str(item.get("stance", "neutral")).strip().lower()
    category = str(item.get("category", "general")).strip().lower() or "general"
    if not claim:
        raise ValueError(f"Evidence {index + 1}: claim cannot be empty")
    if not source:
        raise ValueError(f"Evidence {index + 1}: source is required for provenance")
    if stance not in VALID_STANCES:
        raise ValueError(f"Evidence {index + 1}: stance must be support, oppose, or neutral")
    try:
        reliability = float(item.get("reliability", 0.7))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Evidence {index + 1}: reliability must be a number from 0 to 1") from exc
    if not 0 <= reliability <= 1:
        raise ValueError(f"Evidence {index + 1}: reliability must be between 0 and 1")
    severity = str(item.get("severity") or "medium").strip().lower()
    if severity not in SEVERITY_WEIGHTS:
        raise ValueError(f"Evidence {index + 1}: severity must be low, medium, high, or critical")
    inferred_blocker = stance == "oppose" and bool(LEGACY_BLOCKER.search(claim))
    if inferred_blocker:
        severity = "critical"
    evidence_id = str(item.get("id") or f"E{index + 1}").strip()
    observed_at = str(item.get("observed_at") or item.get("timestamp") or utc_now()).strip()
    return {
        "id": evidence_id,
        "claim": claim,
        "severity": severity,
        "severity_rule": "explicit_unresolved_release_blocker" if inferred_blocker else "declared_or_default",
        "claim_key": str(item.get("claim_key") or "").strip().casefold(),
        "stance": stance,
        "category": category,
        "source": source,
        "source_type": str(item.get("source_type", "user supplied")).strip() or "user supplied",
        "source_ref": str(item.get("source_ref", "")).strip(),
        "reliability": round(reliability, 4),
        "observed_at": observed_at,
        "collected_at": str(item.get("collected_at") or utc_now()),
        "collection_method": str(item.get("collection_method", "manual entry")).strip(),
        "notes": str(item.get("notes", "")).strip(),
    }


def find_conflicts(evidence: list[dict[str, Any]], similarity_threshold: float = 0.22) -> list[dict[str, Any]]:
    """Flag opposing claims with sufficient lexical overlap.

    This is intentionally transparent lexical matching, not semantic NLI.
    The result is a review signal, never proof that claims contradict.
    """
    conflicts: list[dict[str, Any]] = []
    for i, left in enumerate(evidence):
        for right in evidence[i + 1:]:
            if {left["stance"], right["stance"]} != {"support", "oppose"}:
                continue
            a, b = _tokens(left["claim"]), _tokens(right["claim"])
            overlap = a & b
            similarity = len(overlap) / max(1, len(a | b))
            shared_key = bool(left["claim_key"] and left["claim_key"] == right["claim_key"])
            if shared_key or (overlap and similarity >= similarity_threshold):
                conflicts.append({
                    "evidence_a": left["id"],
                    "evidence_b": right["id"],
                    "similarity": round(similarity, 4),
                    "shared_terms": sorted(overlap),
                    "detector": "shared_claim_key" if shared_key else "token_jaccard_v1",
                    "reason": "Opposing stances require human verification",
                })
    return conflicts


def beta_posterior_mean(stats: dict[str, int] | None) -> float:
    """Beta(2,2) posterior mean for source directional-alignment history."""
    stats = stats or {"correct": 0, "incorrect": 0}
    correct = max(0, int(stats.get("correct", 0)))
    incorrect = max(0, int(stats.get("incorrect", 0)))
    return (2 + correct) / (4 + correct + incorrect)


def _apply_source_learning(evidence: list[dict[str, Any]], source_stats: dict[str, dict[str, int]] | None) -> list[dict[str, Any]]:
    stats = source_stats or {}
    adjusted: list[dict[str, Any]] = []
    for item in evidence:
        row = dict(item)
        history = stats.get(item["source"], {"correct": 0, "incorrect": 0})
        observations = int(history.get("correct", 0)) + int(history.get("incorrect", 0))
        posterior = beta_posterior_mean(history)
        # Retain most of the declared reliability; use observed feedback as a
        # modest correction rather than allowing a tiny sample to dominate.
        effective = item["reliability"] if observations == 0 else (0.75 * item["reliability"] + 0.25 * posterior)
        row["declared_reliability"] = item["reliability"]
        row["learned_source_reliability"] = round(posterior, 4) if observations else None
        row["source_feedback_count"] = observations
        row["effective_reliability"] = round(effective, 4)
        adjusted.append(row)
    return adjusted


def normalize_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    if policy is None:
        policy = {}
    if not isinstance(policy, dict):
        raise ValueError("Policy must be an object")
    result = {}
    for field, default, lower, upper in (
        ("approval_threshold", 0.12, -1, 1),
        ("minimum_confidence", 62, 0, 100),
        ("minimum_decision_margin", 0.10, 0, 1),
        ("minimum_evidence_items", 3, 1, 100),
        ("minimum_directional_sources", 2, 1, 100),
    ):
        raw = policy.get(field, default)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not lower <= raw <= upper:
            raise ValueError(f"{field} must be a number from {lower} to {upper}")
        if isinstance(default, int) and field != "minimum_confidence":
            if raw != int(raw):
                raise ValueError(f"{field} must be a whole number")
            raw = int(raw)
        result[field] = raw
    for field, default in (("require_counter_evidence", True), ("high_impact", False)):
        value = policy.get(field, default)
        if not isinstance(value, bool):
            raise ValueError(f"{field} must be a boolean")
        result[field] = value
    categories = policy.get("required_categories", DEFAULT_REQUIRED_CATEGORIES)
    if not isinstance(categories, list) or any(not isinstance(value, str) for value in categories):
        raise ValueError("required_categories must be a list of strings")
    result["required_categories"] = list(dict.fromkeys(value.strip().lower() for value in categories if value.strip()))
    critical = policy.get("critical_evidence_policy", "review")
    if critical not in CRITICAL_POLICIES:
        raise ValueError("critical_evidence_policy must be review or veto")
    result["critical_evidence_policy"] = critical
    return result


def verify_trace(trace: dict[str, Any]) -> bool:
    """Check the recorded input and full trace digests against their contents."""
    payload = deepcopy(trace)
    try:
        provenance = payload["provenance"]
        trace_hash = provenance.pop("trace_sha256")
        inputs = {key: payload[key] for key in ("subject", "question", "evidence", "policy")}
        return trace_hash == _canonical_hash(payload) and provenance["input_sha256"] == _canonical_hash(inputs)
    except (KeyError, TypeError):
        return False


def evaluate_decision(
    subject: str,
    question: str,
    evidence_items: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    source_stats: dict[str, dict[str, int]] | None = None,
    actor: str = "local_user",
) -> dict[str, Any]:
    """Evaluate evidence, then return a fully reproducible audit trace."""
    started = perf_counter()
    subject = subject.strip() if isinstance(subject, str) else ""
    question = question.strip() if isinstance(question, str) else ""
    if not subject or not question:
        raise ValueError("Subject and decision question are required")
    if not isinstance(evidence_items, list) or not evidence_items:
        raise ValueError("Add at least one evidence item before evaluating")
    effective_policy = normalize_policy(policy)
    threshold = effective_policy["approval_threshold"]
    min_confidence = effective_policy["minimum_confidence"]
    min_margin = effective_policy["minimum_decision_margin"]
    minimum_items = effective_policy["minimum_evidence_items"]
    require_counter = effective_policy["require_counter_evidence"]
    required_categories = effective_policy["required_categories"]
    high_impact = effective_policy["high_impact"]
    critical_policy = effective_policy["critical_evidence_policy"]
    if len(evidence_items) > 100:
        raise ValueError("A case can contain up to 100 evidence items")
    evidence = [normalize_evidence(item, i) for i, item in enumerate(evidence_items)]
    ids = [e["id"] for e in evidence]
    if len(ids) != len(set(ids)):
        raise ValueError("Evidence IDs must be unique")
    if "decision" in ids or any(not item_id for item_id in ids):
        raise ValueError("Evidence IDs must be nonempty and cannot use the reserved ID 'decision'")
    fingerprints = {
        (" ".join(e["claim"].casefold().split()), e["source"].casefold(), e["stance"])
        for e in evidence
    }
    if len(fingerprints) != len(evidence):
        raise ValueError("Duplicate evidence from the same source")
    known_sources = source_stats or {}
    source_snapshot = {item["source"]: dict(known_sources[item["source"]])
                       for item in evidence if item["source"] in known_sources}
    evidence = _apply_source_learning(evidence, source_snapshot)
    for item in evidence:
        item["decision_weight"] = round(item["effective_reliability"] * SEVERITY_WEIGHTS[item["severity"]], 4)
    blockers = [e["id"] for e in evidence if e["stance"] == "oppose" and e["severity"] == "critical"]
    conflicts = find_conflicts(evidence)

    support = sum(e["decision_weight"] for e in evidence if e["stance"] == "support")
    oppose = sum(e["decision_weight"] for e in evidence if e["stance"] == "oppose")
    neutral = sum(e["decision_weight"] for e in evidence if e["stance"] == "neutral")
    directional = support + oppose
    total = directional + neutral
    net_score = (support - oppose) / max(directional, 1e-9)
    coverage = directional / max(total, 1e-9)
    margin = abs(net_score)
    directional_items = [e for e in evidence if e["stance"] in {"support", "oppose"}]
    avg_reliability = sum(e["effective_reliability"] for e in directional_items) / max(1, len(directional_items))
    volume = min(1.0, len(directional_items) / 4.0)
    source_diversity = min(1.0, len({e["source"].casefold() for e in directional_items}) / 3.0)

    present_categories = {e["category"] for e in evidence}
    missing_categories = [c for c in required_categories if c not in present_categories]
    missing: list[str] = []
    if not any(e["stance"] == "support" for e in evidence):
        missing.append("No supporting evidence supplied")
    if require_counter and not any(e["stance"] == "oppose" for e in evidence):
        missing.append("No counter-evidence supplied")
    if len(evidence) < minimum_items:
        missing.append(f"Only {len(evidence)} evidence item(s); policy requires at least {minimum_items}")
    if missing_categories:
        missing.append("Missing required evidence categories: " + ", ".join(missing_categories))
    source_count = len({e["source"].casefold() for e in directional_items})
    minimum_sources = effective_policy["minimum_directional_sources"]
    if source_count < minimum_sources:
        missing.append(f"Only {source_count} directional source(s); policy requires at least {minimum_sources}")
    if conflicts:
        missing.append("Conflicting evidence requires human inspection")

    # Explicit heuristic, NOT a calibrated probability.
    components = {
        "directional_coverage": round(coverage, 4),
        "decision_margin": round(margin, 4),
        "average_effective_source_reliability": round(avg_reliability, 4),
        "evidence_volume_factor": round(volume, 4),
        "source_diversity_factor": round(source_diversity, 4),
    }
    raw_confidence = 100 * (
        0.25 * coverage + 0.30 * margin + 0.20 * avg_reliability + 0.15 * volume + 0.10 * source_diversity
    )
    conflict_penalty = min(30.0, 12.0 * len(conflicts))
    missing_penalty = min(20.0, 4.0 * len(missing_categories) + (4.0 if len(evidence) < minimum_items else 0.0))
    confidence = round(max(0.0, min(99.0, raw_confidence - conflict_penalty - missing_penalty)), 2)
    components.update({
        "weighted_raw_score": round(raw_confidence, 2),
        "conflict_penalty_points": round(conflict_penalty, 2),
        "missing_coverage_penalty_points": round(missing_penalty, 2),
        "confidence_score": confidence,
    })

    review_reasons: list[str] = []
    if conflicts:
        review_reasons.append("Conflicting evidence detected")
    if missing:
        review_reasons.extend(missing)
    if confidence < min_confidence:
        review_reasons.append(f"Confidence {confidence:.1f} is below policy minimum {min_confidence:.1f}")
    if margin < min_margin:
        review_reasons.append(f"Decision margin {margin:.2f} is below policy minimum {min_margin:.2f}")
    if high_impact:
        review_reasons.append("High-impact policy requires human approval")

    if blockers and critical_policy == "review":
        review_reasons.insert(0, "Critical opposing evidence requires human verification: " + ", ".join(blockers))
    if blockers and critical_policy == "veto" and not high_impact:
        decision = "REJECT"
        rationale = "Critical evidence veto triggered by: " + ", ".join(blockers)
    elif review_reasons:
        decision = "REVIEW"
        rationale = "The policy requires human review before an approval or rejection can be finalized."
    elif net_score >= threshold:
        decision = "APPROVE"
        rationale = "Weighted supporting evidence meets the configured approval threshold and review gates passed."
    else:
        decision = "REJECT"
        rationale = "Weighted opposing evidence exceeds the configured approval threshold and review gates passed."

    # Edges use only identifiers, making this safe to render as a graph.
    graph = {
        "nodes": ([{"id": e["id"], "type": "evidence", "label": e["id"], "category": e["category"], "stance": e["stance"]} for e in evidence]
                  + [{"id": "decision", "type": "decision", "label": decision}]),
        "edges": ([{"from": e["id"], "to": "decision", "relation": e["stance"]} for e in evidence]
                  + [{"from": c["evidence_a"], "to": c["evidence_b"], "relation": "conflicts"} for c in conflicts]),
    }
    input_payload = {"subject": subject, "question": question, "evidence": evidence, "policy": effective_policy}
    input_hash = _canonical_hash(input_payload)
    trace_id = f"TC-{uuid4().hex}"
    elapsed_ms = round((perf_counter() - started) * 1000, 3)
    trace = {
        "schema_version": "1.1",
        "engine_version": ENGINE_VERSION,
        "trace_id": trace_id,
        "created_at": utc_now(),
        "actor": actor,
        "subject": subject,
        "question": question,
        "decision": decision,
        "confidence": confidence,
        "confidence_type": "heuristic_score_not_calibrated_probability",
        "net_score": round(net_score, 4),
        "rationale": rationale,
        "review_required": decision == "REVIEW",
        "review_reasons": review_reasons if decision == "REVIEW" else [],
        "critical_blocker_ids": blockers,
        "policy": effective_policy,
        "score_components": components,
        "evidence_summary": {
            "support_weight": round(support, 4), "oppose_weight": round(oppose, 4),
            "neutral_weight": round(neutral, 4), "evidence_count": len(evidence),
            "directional_source_count": source_count,
            "present_categories": sorted(present_categories),
            "missing_categories": missing_categories,
        },
        "evidence": evidence,
        "source_stats_snapshot": source_snapshot,
        "conflicts": conflicts,
        "evidence_graph": graph,
        "missing_information": missing,
        "provenance": {
            "input_sha256": input_hash,
            "trace_hash_algorithm": "SHA-256 over canonicalized normalized input and policy",
            "created_at": utc_now(),
        },
        "performance": {"evaluation_latency_ms": elapsed_ms},
        "limitations": [
            "Conflict flags use shared claim keys or token Jaccard overlap and require verification.",
            "Confidence is a documented heuristic score, not a calibrated probability.",
            "Source learning measures directional alignment with recorded outcomes, not objective source truth.",
            "Sample cases are synthetic; validate on representative real data before operational use.",
            "High-impact decisions must be reviewed by an accountable human.",
        ],
    }
    trace["provenance"]["trace_sha256"] = _canonical_hash(trace)
    return trace


def replay_matches(trace: dict[str, Any]) -> bool:
    """Re-evaluate a current-engine trace using its stored source history."""
    if trace.get("engine_version") != ENGINE_VERSION or "source_stats_snapshot" not in trace:
        raise ValueError("Replay requires a trace with a current-engine source snapshot")
    if not verify_trace(trace):
        return False
    replay = evaluate_decision(trace["subject"], trace["question"], trace["evidence"],
                               trace["policy"], trace["source_stats_snapshot"])
    fields = ("decision", "confidence", "net_score", "review_reasons", "critical_blocker_ids",
              "score_components", "conflicts", "missing_information", "evidence_graph")
    return all(trace[field] == replay[field] for field in fields)


def attribute_outcome(trace: dict[str, Any], actual_outcome: str, outcome_source: str = "human verified", notes: str = "") -> dict[str, Any]:
    actual = str(actual_outcome).strip().upper()
    if actual not in {"APPROVE", "REJECT"}:
        raise ValueError("Actual outcome must be APPROVE or REJECT")
    predicted = str(trace.get("decision", "REVIEW")).upper()
    comparable = predicted in {"APPROVE", "REJECT"}
    correct = bool(comparable and predicted == actual)
    if not comparable:
        error_type = "UNRESOLVED_REVIEW"
    elif correct:
        error_type = "NONE"
    elif predicted == "APPROVE":
        error_type = "FALSE_POSITIVE"
    else:
        error_type = "FALSE_NEGATIVE"

    by_source: dict[str, list[dict[str, Any]]] = {}
    for ev in trace.get("evidence", []):
        if ev.get("stance") in {"support", "oppose"}:
            by_source.setdefault(ev.get("source", "Unknown"), []).append(ev)
    source_attribution = []
    for source, items in by_source.items():
        aligned_count = sum(
            (ev["stance"] == "support" and actual == "APPROVE") or
            (ev["stance"] == "oppose" and actual == "REJECT")
            for ev in items
        )
        # One learning observation per source per completed decision.
        if aligned_count * 2 == len(items):
            aligned = None  # mixed evidence from one source; do not update its score
        else:
            aligned = aligned_count * 2 > len(items)
        source_attribution.append({
            "source": source,
            "evidence_ids": [ev.get("id") for ev in items],
            "stance_counts": {"support": sum(ev["stance"] == "support" for ev in items), "oppose": sum(ev["stance"] == "oppose" for ev in items)},
            "directionally_aligned_with_actual": aligned,
            "attribution_note": "Directional alignment only; this is not proof that the source caused the outcome.",
        })
    return {
        "trace_id": trace["trace_id"],
        "predicted": predicted,
        "actual": actual,
        "comparable": comparable,
        "correct": correct if comparable else None,
        "error_type": error_type,
        "confidence_at_decision": trace.get("confidence"),
        "outcome_source": outcome_source.strip() or "human verified",
        "notes": notes.strip(),
        "source_attribution": source_attribution,
        "recorded_at": utc_now(),
        "learning_method": "Beta(2,2) source-alignment posterior; 75% declared reliability + 25% learned posterior after feedback exists",
    }


def graph_edges(trace: dict[str, Any]) -> list[dict[str, str]]:
    return list(trace.get("evidence_graph", {}).get("edges", []))
