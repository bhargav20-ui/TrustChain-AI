"""Deterministic evidence assessment with feedback-based calibration."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import re
import json
from uuid import uuid4

SEVERITIES = {"low": 0.5, "medium": 1.0, "high": 1.5, "critical": 2.0}
DEFAULT_POLICY = {
    "required_categories": [],
    "minimum_evidence": 2,
    "minimum_margin": 0.25,
    "minimum_confidence": 0.65,
}


def digest(value):
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(canonical.encode()).hexdigest()


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")
    return value.strip()


def fraction(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError(f"{label} must be a number from 0 to 1.")
    return value


def normalize_policy(policy):
    if not isinstance(policy, dict) or policy.keys() - DEFAULT_POLICY.keys():
        raise ValueError("Invalid policy fields.")
    policy = DEFAULT_POLICY | policy
    categories = policy["required_categories"]
    if not isinstance(categories, list):
        raise ValueError("Required categories must be a list.")
    policy["required_categories"] = sorted({text(category, "Category").casefold() for category in categories})
    count = policy["minimum_evidence"]
    if type(count) is not int or not 1 <= count <= 100:
        raise ValueError("Minimum evidence must be an integer from 1 to 100.")
    for field in ("minimum_margin", "minimum_confidence"):
        fraction(policy[field], field)
    return policy


def explicit_blocker(claim):
    """Conservative escalation for unresolved release blockers. Never reduce supplied severity."""
    for sentence in re.split(r"[.!?;\n]", claim.casefold()):
        if re.search(r"\b(no|not|without|never|resolved|fixed|closed)\b", sentence):
            continue
        if (re.search(r"\b(critical|p0|sev[- ]?1)\b", sentence)
                and re.search(r"\b(unresolved|open|outstanding|active)\b", sentence)
                and re.search(r"\b(blocker|blocking|blocks?|defect|bug|incident)\b", sentence)):
            return True
    return False


def assess(case, history=None):
    if not isinstance(case, dict):
        raise ValueError("Case must be an object.")
    subject = text(case.get("subject"), "Case title")
    question = text(case.get("question"), "Decision question")
    policy = normalize_policy(case.get("policy", {}))
    records = case.get("evidence")
    if not isinstance(records, list) or len(records) > 100:
        raise ValueError("Evidence must be a list of up to 100 records.")
    history = history or {}
    used_history = {}
    evidence = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Every evidence record must be an object.")
        claim, topic, category, source, reference = (
            text(record.get(field), field.title())
            for field in ("claim", "topic", "category", "source", "reference")
        )
        stance = record.get("stance")
        severity = record.get("severity", "medium")
        if stance not in ("support", "oppose", "neutral") or severity not in tuple(SEVERITIES):
            raise ValueError("Invalid stance or severity.")
        if stance == "oppose" and explicit_blocker(claim):
            severity = "critical"
        reliability = fraction(record.get("reliability"), "Source reliability")
        key = source.casefold()
        fingerprint = (key, reference.casefold(), " ".join(claim.casefold().split()))
        if fingerprint in seen:
            raise ValueError("Duplicate evidence from the same source and reference.")
        seen.add(fingerprint)
        aligned, total = history.get(key, (0, 0))
        used_history[key] = [aligned, total]
        effective = reliability if not total else (4 * reliability + aligned) / (4 + total)
        evidence.append({
            "id": f"E{len(evidence) + 1}", "claim": claim, "topic": topic.casefold(),
            "category": category.casefold(), "source": source, "reference": reference,
            "stance": stance, "severity": severity, "reliability": reliability,
            "effective_reliability": effective, "weight": effective * SEVERITIES[severity],
        })

    conflicts = [
        [a["id"], b["id"]] for a, b in combinations(evidence, 2)
        if a["topic"] == b["topic"] and {a["stance"], b["stance"]} == {"support", "oppose"}
    ]
    blockers = [e["id"] for e in evidence if e["stance"] == "oppose" and e["severity"] == "critical"]
    directional = [e for e in evidence if e["stance"] != "neutral" and e["weight"] > 0]
    support = sum(e["weight"] for e in directional if e["stance"] == "support")
    oppose = sum(e["weight"] for e in directional if e["stance"] == "oppose")
    margin = (support - oppose) / (support + oppose) if directional else 0
    prediction = ("APPROVE" if margin > 0 else "REJECT") if margin else None
    average = sum(e["effective_reliability"] for e in directional) / len(directional) if directional else 0
    confidence = round(average * abs(margin), 4)
    categories = {e["category"] for e in evidence if e["effective_reliability"] > 0}
    missing = sorted(set(policy["required_categories"]) - categories)
    reasons = []
    if blockers:
        reasons.append("Critical opposition requires human review.")
    if conflicts:
        reasons.append("Evidence gives opposing assessments of the same topic.")
    if missing:
        reasons.append("Required categories are missing.")
    if len(directional) < policy["minimum_evidence"]:
        reasons.append("Too little usable directional evidence.")
    if prediction is None or abs(margin) < policy["minimum_margin"]:
        reasons.append("Decision margin is insufficient.")
    if confidence < policy["minimum_confidence"]:
        reasons.append("Confidence is below the configured minimum.")
    decision = "REVIEW" if reasons else prediction
    case = {"subject": subject, "question": question, "policy": policy, "evidence": evidence}
    return {
        "version": 1, "case": case, "history_snapshot": used_history, "decision": decision,
        "prediction": prediction, "confidence": confidence, "conflicts": conflicts,
        "missing_categories": missing, "critical_blockers": blockers, "review_reasons": reasons,
        "scores": {"support": support, "oppose": oppose, "margin": margin, "mean_reliability": average},
        "graph": {
            "nodes": [{"id": e["id"], "label": e["claim"]} for e in evidence] + [{"id": "decision", "label": decision}],
            "edges": [{"from": e["id"], "to": "decision", "type": e["stance"]} for e in evidence]
            + [{"from": a, "to": b, "type": "conflict"} for a, b in conflicts],
        },
    }


def create_trace(case, history=None):
    trace = {"id": uuid4().hex, **assess(case, history)}
    return trace | {"sha256": digest(trace)}


def verify(trace):
    return trace.get("sha256") == digest({k: v for k, v in trace.items() if k != "sha256"})


def compare(trace, actual, reference):
    if actual not in ("APPROVE", "REJECT"):
        raise ValueError("Choose a verified outcome.")
    reference = text(reference, "Outcome reference")
    votes = {}
    for record in trace["case"]["evidence"]:
        if record["stance"] == "neutral":
            continue
        key = record["source"].casefold()
        predicted = "APPROVE" if record["stance"] == "support" else "REJECT"
        votes.setdefault(key, Counter())[predicted] += 1
    attribution = {
        source: counts[actual] > (sum(counts.values()) / 2)
        for source, counts in votes.items() if counts["APPROVE"] != counts["REJECT"]
    }
    prediction = trace["prediction"]
    error = {
        (None, actual): "NO_DIRECTIONAL_PREDICTION",
        (actual, actual): "MATCH",
        ("APPROVE", "REJECT"): "FALSE_APPROVAL",
        ("REJECT", "APPROVE"): "FALSE_REJECTION",
    }[prediction, actual]
    return {"actual": actual, "reference": reference, "prediction": prediction,
            "decision": trace["decision"], "comparison": error, "source_alignment": attribution}
