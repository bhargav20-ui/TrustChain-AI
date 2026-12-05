from __future__ import annotations

from hashlib import sha256
from html import escape
import json
import logging
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import storage
from engine import (
    CRITICAL_POLICIES,
    ENGINE_VERSION,
    SEVERITY_WEIGHTS,
    attribute_outcome,
    beta_posterior_mean,
    evaluate_decision,
    normalize_policy,
    replay_matches,
)
from evaluation import load_cases, run_benchmark

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="TrustChain AI", page_icon="⛓️", layout="wide", initial_sidebar_state="expanded")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("trustchain")


def event_log(event: str, **details) -> None:
    logger.info(json.dumps({"event": event, **details}))

st.html(ROOT / "assets" / "workspace.css")

with st.sidebar:
    st.title("TrustChain AI")
    page = st.radio("Workspace", ["Decision Studio", "Audit Explorer", "Outcome Learning", "Evaluation Lab", "Monitoring", "Method & Requirements"])
    st.divider()
    st.caption("SpectoV National Hackathon · SNH-AI-05")
    st.caption(f"Engine v{ENGINE_VERSION} · SQLite audit store")


def _load_sample() -> dict:
    return json.loads((ROOT / "data" / "sample_case.json").read_text(encoding="utf-8"))


def _render_graph(trace: dict) -> None:
    evidence = trace.get("evidence", [])
    if not evidence:
        st.info("No evidence nodes in this trace.")
        return
    width = min(len(evidence), 8)
    positions = {ev["id"]: (index % width, index // width + 1)
                 for index, ev in enumerate(evidence)}
    decision_x = (width - 1) / 2
    max_row = max(y for _, y in positions.values())
    fig = go.Figure()
    edge_x, edge_y = [], []
    for x, y in positions.values():
        edge_x.extend((x, decision_x, None))
        edge_y.extend((y, 0, None))
    fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines",
                             line=dict(width=1, color="#94a3b8"), hoverinfo="skip"))
    conflict_x, conflict_y = [], []
    for conflict in trace.get("conflicts", []):
        left = positions[conflict["evidence_a"]]
        right = positions[conflict["evidence_b"]]
        conflict_x.extend((left[0], right[0], None))
        conflict_y.extend((left[1], right[1], None))
    if conflict_x:
        fig.add_trace(go.Scatter(x=conflict_x, y=conflict_y, mode="lines",
                                 line=dict(width=2, color="#dc2626", dash="dash"), hoverinfo="skip"))
    colors = {"support": "#059669", "oppose": "#dc2626", "neutral": "#64748b"}
    blockers = set(trace.get("critical_blocker_ids", []))
    fig.add_trace(go.Scatter(
        x=[positions[ev["id"]][0] for ev in evidence],
        y=[positions[ev["id"]][1] for ev in evidence],
        mode="markers+text",
        marker=dict(size=20, color=[colors[ev["stance"]] for ev in evidence],
                    symbol=["diamond" if ev["id"] in blockers else "circle" for ev in evidence]),
        text=[escape(ev["id"]) if len(ev["id"]) <= 18 else "" for ev in evidence],
        textposition="top center",
        customdata=[[escape(str(ev[field])) for field in ("id", "source", "claim")] for ev in evidence],
        hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<br>%{customdata[2]}<extra></extra>",
    ))
    decision_color = {"APPROVE": "#15803d", "REJECT": "#b91c1c", "REVIEW": "#d97706"}.get(trace["decision"], "#334155")
    fig.add_trace(go.Scatter(x=[decision_x], y=[0], mode="markers+text",
                             marker=dict(size=38, symbol="diamond", color=decision_color, line=dict(width=1, color="white")),
                             text=[trace["decision"]], textposition="bottom center", name="Decision"))
    fig.update_layout(height=max(300, 130 + 62 * max_row), margin=dict(l=10, r=10, t=35, b=40), showlegend=False,
                      xaxis=dict(visible=False, range=[-0.7, width - .3]),
                      yaxis=dict(visible=False, range=[-.55, max_row + .5]), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    st.caption("Diamonds mark critical blockers. Dashed red links flag possible conflicts.")


def _show_trace(trace: dict, key_suffix: str = "") -> None:
    st.text(f"{trace['subject']} · {trace['trace_id']}")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Decision", trace["decision"])
    col2.metric("Confidence heuristic", f"{trace['confidence']:.2f}/100")
    col3.metric("Conflict flags", len(trace.get("conflicts", [])))
    col4.metric("Critical blockers", len(trace.get("critical_blocker_ids", [])))
    if trace["decision"] == "REVIEW":
        st.warning(trace["rationale"])
    elif trace["decision"] == "REJECT":
        st.error(trace["rationale"])
    else:
        st.success(trace["rationale"])
    if trace.get("review_reasons"):
        st.markdown("**Review reasons**")
        for reason in trace["review_reasons"]:
            st.text(reason)
    st.markdown("#### Evidence graph")
    _render_graph(trace)
    st.markdown("#### Provenance register")
    evidence_rows = []
    for ev in trace["evidence"]:
        evidence_rows.append({
            "ID": ev["id"], "Severity": ev.get("severity", "medium"), "Stance": ev["stance"], "Category": ev["category"],
            "Source": ev["source"], "Source type": ev["source_type"],
            "Reference": ev["source_ref"], "Declared reliability": ev["declared_reliability"],
            "Effective reliability": ev["effective_reliability"], "Decision weight": ev.get("decision_weight", ev["effective_reliability"]), "Observed at": ev["observed_at"],
        })
    st.dataframe(pd.DataFrame(evidence_rows), width="stretch", hide_index=True)
    with st.expander("Confidence calculation and decision policy"):
        st.json({"score_components": trace["score_components"], "evidence_summary": trace["evidence_summary"], "policy": trace["policy"]})
    with st.expander("Machine-readable decision trace (JSON)"):
        st.json(trace)
    st.download_button("Download complete audit trace · JSON", json.dumps(trace, indent=2),
                       file_name=f"{trace['trace_id']}.json", mime="application/json", key=f"trace_download_{key_suffix}_{trace['trace_id']}")


def render_page() -> None:
    st.title(page)
    if page == "Decision Studio":
        st.caption("Evaluate a case against an explicit policy and save its evidence trail.")
        preset_col, upload_col = st.columns([1, 2])
        with preset_col:
            use_sample = st.toggle("Load a synthetic demo case", value=False,
                                   help="Turn this on only to explore the pre-filled example. Turn it off to start with a blank case.")
        with upload_col:
            uploaded = st.file_uploader("Import your own JSON case", type=["json"], help="Accepts an object containing subject, question, policy and evidence, or a raw evidence array.")
        sample = _load_sample() if use_sample else {"subject": "", "question": "", "policy": {"approval_threshold": 0.12, "minimum_confidence": 62, "minimum_decision_margin": 0.10, "minimum_evidence_items": 3, "require_counter_evidence": True, "required_categories": [], "high_impact": False}, "evidence": []}
        if use_sample:
            demo = st.selectbox("Demo case", ["Vendor approval", "Software release blocker"])
            if demo == "Software release blocker":
                sample = next(case for case in load_cases() if case["case_id"] == "TC-B09-CRITICAL-RELEASE-BLOCKER")
        template = {"subject": "Your case or entity ID", "question": "What decision should be made?", "policy": {"approval_threshold": 0.12, "minimum_confidence": 62, "minimum_decision_margin": 0.10, "minimum_evidence_items": 3, "require_counter_evidence": True, "required_categories": ["identity", "compliance"], "high_impact": False}, "evidence": [{"id": "E-01", "claim": "Describe one verifiable fact", "stance": "support", "category": "identity", "source": "Source name", "source_type": "document / API / database / human", "source_ref": "document ID or URL", "reliability": 0.8, "observed_at": "2026-12-05T10:00:00+05:30", "collection_method": "manual / API / import", "notes": "Optional context"}]}
        st.download_button("Download blank JSON template", json.dumps(template, indent=2), file_name="trustchain-case-template.json", mime="application/json")
        if uploaded is not None:
            try:
                if uploaded.size > 1_000_000:
                    raise ValueError("Case files must be at most 1 MB")
                imported = json.loads(uploaded.getvalue().decode("utf-8"))
                if isinstance(imported, list):
                    sample["evidence"] = imported
                elif isinstance(imported, dict) and "evidence" in imported:
                    if "policy" in imported:
                        imported["policy"] = normalize_policy(imported["policy"])
                    for field in ("subject", "question"):
                        if field in imported and not isinstance(imported[field], str):
                            raise ValueError(f"{field} must be text")
                    sample.update(imported)
                else:
                    raise ValueError("Provide an evidence array or a case object with evidence.")
            except (ValueError, RecursionError) as exc:
                st.error(f"Could not load case: {exc}")
                st.stop()
            rows = sample["evidence"]
            if not isinstance(rows, list) or len(rows) > 100 or any(not isinstance(row, dict) for row in rows):
                st.error("Evidence must be an array of up to 100 JSON objects.")
                st.stop()
        case_key = sha256(json.dumps(sample, sort_keys=True).encode()).hexdigest()
        c1, c2 = st.columns(2)
        with c1:
            subject = st.text_input("Subject / case ID", value=sample.get("subject", ""), placeholder="e.g. Case 2026-001 / Project Orion")
        with c2:
            question = st.text_input("Decision question", value=sample.get("question", ""), placeholder="e.g. Does the available evidence meet the release criteria?")

        st.markdown("#### Evidence register")
        st.caption("Reliability is an initial source-quality estimate between 0 and 1. A source reference can be a document ID, URL, record key or other locator. Category is free text: use consistent labels for evidence that should satisfy the same requirement. Avoid putting secrets or personal data into demo cases.")
        evidence_columns = ["id", "claim", "stance", "severity", "claim_key", "category", "source", "source_type", "source_ref", "reliability", "observed_at", "collection_method", "notes"]
        frame = pd.DataFrame(sample.get("evidence", []))
        for col, default in [("id", ""), ("claim", ""), ("stance", "support"), ("severity", "medium"), ("claim_key", ""), ("category", "general"), ("source", ""), ("source_type", "user supplied"), ("source_ref", ""), ("reliability", 0.7), ("observed_at", ""), ("collection_method", "manual entry"), ("notes", "")]:
            if col not in frame.columns:
                frame[col] = default
        frame = frame[evidence_columns]
        edited = st.data_editor(
            frame, num_rows="dynamic", width="stretch", key=f"evidence_editor_{case_key}",
            column_config={
                "severity": st.column_config.SelectboxColumn("Severity", options=list(SEVERITY_WEIGHTS), default="medium"),
                "claim_key": st.column_config.TextColumn("Claim key", help="Use the same key for evidence about the same assertion."),
                "stance": st.column_config.SelectboxColumn("stance", options=["support", "oppose", "neutral"], required=True),
                "reliability": st.column_config.NumberColumn("reliability", min_value=0.0, max_value=1.0, step=0.05, format="%.2f", required=True),
                "category": st.column_config.TextColumn("category", help="Enter any category relevant to this case, e.g. identity, compliance, safety, quality, delivery."),
            },
        )
        with st.expander("Decision policy and review gates", expanded=False):
            policy_seed = sample.get("policy", {})
            critical_policy = st.selectbox("Critical opposing evidence", CRITICAL_POLICIES,
                                           index=CRITICAL_POLICIES.index(policy_seed.get("critical_evidence_policy", "review")),
                                           help="Review requires human verification. Veto rejects unless high-impact review is enabled.")
            p1, p2, p3 = st.columns(3)
            with p1:
                threshold = st.slider("Approval threshold", -1.0, 1.0, float(policy_seed.get("approval_threshold", 0.12)), 0.02)
            with p2:
                min_confidence = st.slider("Minimum confidence score", 0.0, 100.0, float(policy_seed.get("minimum_confidence", 62)), 1.0)
            with p3:
                min_margin = st.slider("Minimum decision margin", 0.0, 1.0, float(policy_seed.get("minimum_decision_margin", 0.10)), 0.02)
            p4, p5 = st.columns(2)
            with p4:
                min_items = st.number_input("Minimum evidence items", min_value=1, max_value=100, value=int(policy_seed.get("minimum_evidence_items", 3)))
                min_sources = st.number_input("Minimum directional sources", min_value=1, max_value=100,
                                              value=int(policy_seed.get("minimum_directional_sources", 2)))
                require_counter = st.checkbox("Require counter-evidence", value=bool(policy_seed.get("require_counter_evidence", True)))
            with p5:
                required_categories_text = st.text_input(
                    "Required categories (comma-separated; leave blank for none)",
                    value=", ".join(policy_seed.get("required_categories", [])),
                    help="These names must match the categories you enter in the evidence register. You can use any category names."
                )
                required_categories = [item.strip() for item in required_categories_text.split(",") if item.strip()]
                high_impact = st.checkbox("High-impact decision: force human review", value=bool(policy_seed.get("high_impact", False)))
        if st.button("⚡ Evaluate and save audit trace", type="primary", width="stretch"):
            try:
                rows = edited.fillna("").to_dict(orient="records")
                policy = {"approval_threshold": threshold, "minimum_confidence": min_confidence,
                          "minimum_decision_margin": min_margin, "minimum_evidence_items": int(min_items),
                          "minimum_directional_sources": int(min_sources), "require_counter_evidence": require_counter, "required_categories": required_categories,
                          "high_impact": high_impact, "critical_evidence_policy": critical_policy}
                trace = evaluate_decision(subject, question, rows, policy, storage.get_source_stats())
                storage.save_decision(trace)
                st.session_state["active_trace"] = (case_key, trace)
                st.success("Decision evaluated. The complete trace and provenance were saved to the local audit store.")
                event_log("decision_created", trace_id=trace["trace_id"], decision=trace["decision"])
            except ValueError as exc:
                st.error(str(exc))
        saved = st.session_state.get("active_trace")
        if saved and saved[0] == case_key:
            _, trace = saved
            st.divider()
            st.subheader("Latest decision result")
            _show_trace(trace, "studio")

    elif page == "Audit Explorer":
        st.caption("Inspect and replay saved decisions.")
        decisions = storage.list_decisions()
        if decisions:
            subject_filter, decision_filter = st.columns(2)
            search = subject_filter.text_input("Find by subject or trace ID").strip().casefold()
            status = decision_filter.selectbox("Decision", ("All", "APPROVE", "REJECT", "REVIEW"))
            decisions = [
                row for row in decisions
                if (status == "All" or row["decision"] == status)
                and (search in row["subject"].casefold() or search in row["trace_id"].casefold())
            ]
            if not decisions:
                st.info("No decisions match these filters.")
                return
        if not decisions:
            st.info("No saved decisions yet. Create one in Decision Studio.")
        else:
            df = pd.DataFrame(decisions)
            st.dataframe(df, width="stretch", hide_index=True)
            options = {row["trace_id"]: f"{row['subject']} · {row['decision']} · {row['trace_id']}"
                       for row in decisions}
            selected = st.selectbox("Open a decision trace", list(options), format_func=options.__getitem__)
            trace = storage.get_decision(selected)
            if trace:
                st.divider()
                st.success("Stored trace integrity verified")
                if trace.get("engine_version") == ENGINE_VERSION and "source_stats_snapshot" in trace:
                    if st.button("Replay saved decision"):
                        if replay_matches(trace):
                            st.success("Replay matched the recorded decision, confidence and review gates.")
                        else:
                            st.error("Replay differs from the recorded decision.")
                _show_trace(trace, "audit")
                outcome = storage.get_outcome(selected)
                if outcome:
                    st.markdown("#### Recorded outcome")
                    st.json(outcome)

    elif page == "Outcome Learning":
        st.caption("Record a verified outcome and compare it with the original decision.")
        pending = storage.list_decisions(awaiting_outcome=True)
        previous = st.session_state.pop("saved_feedback", None)
        if previous:
            st.success(f"Verified outcome saved · {previous['actual']} · {previous['error_type']}")
            with st.expander("Feedback details"):
                st.json(previous)
        if not pending:
            st.info("No decisions awaiting outcome feedback. Create a decision first, or all saved decisions already have feedback.")
        else:
            options = {row["trace_id"]: f"{row['subject']} · {row['decision']} · {row['trace_id']}"
                       for row in pending}
            selected = st.selectbox("Decision awaiting outcome", list(options), format_func=options.__getitem__)
            trace = storage.get_decision(selected)
            if trace:
                st.write(f"**Predicted:** {trace['decision']} · **Confidence heuristic:** {trace['confidence']:.1f}/100")
                st.caption("For REVIEW decisions, the actual outcome is still useful, but this is reported as an unresolved review rather than a model false positive/negative.")
                with st.form("outcome_form"):
                    actual = st.selectbox("Verified actual outcome", ["APPROVE", "REJECT"])
                    outcome_source = st.text_input("Outcome verification source", value="Human verified")
                    notes = st.text_area("Verification notes", placeholder="What evidence established the actual outcome?")
                    submitted = st.form_submit_button("Record verified outcome and update learning", type="primary")
                if submitted:
                    try:
                        feedback = attribute_outcome(trace, actual, outcome_source, notes)
                        saved = storage.save_outcome(feedback)
                        if saved:
                            st.session_state["saved_feedback"] = feedback
                            st.rerun()
                        else:
                            st.warning("Feedback already exists for this decision. Duplicate learning was prevented.")
                    except ValueError as exc:
                        st.error(str(exc))
        st.divider()
        st.markdown("#### Learned source reliability")
        stats = storage.get_source_stats()
        if stats:
            rows = []
            for source, counts in stats.items():
                total = counts["correct"] + counts["incorrect"]
                rows.append({"Source": source, "Aligned": counts["correct"], "Not aligned": counts["incorrect"],
                             "Observations": total, "Beta(2,2) posterior mean": round(beta_posterior_mean(counts), 3)})
            st.dataframe(pd.DataFrame(rows).sort_values("Observations", ascending=False), width="stretch", hide_index=True)
            st.caption("Source scores reflect directional alignment with recorded decisions, not proof of source truth. New decisions use 75% declared reliability + 25% learned posterior after feedback exists.")
        else:
            st.info("No source feedback recorded yet. Complete a decision and record a verified outcome to begin learning.")
        outcomes = storage.list_outcomes()
        if outcomes:
            st.markdown("#### Outcome history")
            st.dataframe(pd.DataFrame(outcomes), width="stretch", hide_index=True)

    elif page == "Evaluation Lab":
        st.caption("Run the nine reproducible cases against the current engine.")
        st.warning("Benchmark data is synthetic and designed to exercise system behaviour. It is not evidence of production accuracy or real-world generalization.")
        if st.button("Run all benchmark cases", type="primary"):
            try:
                result = run_benchmark()
                storage.log_event("INFO", "benchmark_completed", "Synthetic benchmark completed", {"case_count": result["case_count"], "selective_accuracy": result["selective_accuracy"], "decision_coverage": result["decision_coverage"]})
                st.session_state["benchmark_result"] = result
            except ValueError as exc:
                st.error(str(exc))
        result = st.session_state.get("benchmark_result")
        if result:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Cases", result["case_count"])
            m2.metric("Decision coverage", f"{result['decision_coverage']:.0%}")
            m3.metric("Selective accuracy", "—" if result["selective_accuracy"] is None else f"{result['selective_accuracy']:.0%}")
            m4.metric("Mean latency", f"{result['mean_latency_ms']:.3f} ms")
            metric_columns = st.columns(4)
            for column, label, key in zip(metric_columns,
                ("Decision accuracy", "Review rate", "Approve precision", "Approve recall"),
                ("decision_accuracy", "review_rate", "precision_approve", "recall_approve")):
                value = result[key]
                column.metric(label, "—" if value is None else f"{value:.1%}")
            st.caption(result["interpretation"])
            confusion = pd.DataFrame([
                {"Metric": "True approve", "Count": result["true_approve"]},
                {"Metric": "True reject", "Count": result["true_reject"]},
                {"Metric": "False positive", "Count": result["false_positive"]},
                {"Metric": "False negative", "Count": result["false_negative"]},
            ])
            st.dataframe(confusion, width="stretch", hide_index=True)
            st.markdown("#### Case-by-case results")
            st.dataframe(pd.DataFrame(result["results"]), width="stretch", hide_index=True)
            st.download_button("Download benchmark report · JSON", json.dumps(result, indent=2), file_name="trustchain-benchmark-report.json", mime="application/json")

    elif page == "Monitoring":
        st.caption("Inspect SQLite health, activity and outcome metrics.")
        health = storage.health_check()
        metrics = storage.get_metrics()
        status_col, db_col, size_col = st.columns(3)
        status_col.metric("Database status", health["status"].upper())
        db_col.metric("Saved decisions", metrics["total_decisions"])
        size_col.metric("Database size", f"{health['database_bytes'] / 1024:.1f} KB")
        st.json({"health_check": health, "runtime_metrics": metrics})
        a, b, c, d = st.columns(4)
        a.metric("Review rate", "—" if metrics["review_rate"] is None else f"{metrics['review_rate']:.0%}")
        b.metric("Feedback records", metrics["feedback_count"])
        c.metric("False positives", metrics["false_positives"])
        d.metric("False negatives", metrics["false_negatives"])
        st.caption("Metrics are calculated from this installation's local SQLite history. Empty metrics mean no user decisions or outcomes have been recorded yet.")
        st.markdown("#### Recent operational events")
        events = storage.list_events(100)
        if events:
            event_rows = [{"Recorded at": e["recorded_at"], "Level": e["level"], "Event": e["event_type"], "Message": e["message"], "Details": json.dumps(e["details"])} for e in events]
            st.dataframe(pd.DataFrame(event_rows), width="stretch", hide_index=True)
        else:
            st.info("No operational events recorded yet.")
        with st.expander("Database integrity check"):
            st.code("PRAGMA integrity_check;", language="sql")
            if st.button("Run SQLite integrity check"):
                import sqlite3
                with storage.transaction() as conn:
                    result = conn.execute("PRAGMA integrity_check").fetchone()[0]
                st.success(f"SQLite integrity result: {result}") if result == "ok" else st.error(f"Database integrity warning: {result}")

    else:
        st.caption("Inspect how each SpectoV requirement maps to the application.")
        st.markdown("#### SpectoV challenge mapping · SNH-AI-05 TrustChain AI")
        mapping = [
            ("Evidence used and provenance", "Each item records source, source type, locator/reference, observation time, collection method and reliability."),
            ("Conflict detection", "Opposing claims with a shared claim key or token overlap are flagged in the graph. The default critical-blocker policy requires human verification."),
            ("Confidence and missing information", "A visible heuristic score is calculated; missing required categories, missing counter-evidence, thin evidence and low margin are surfaced."),
            ("Machine-readable decision trace", "Every decision stores policy, normalized evidence, score components, graph, limitations, latency and SHA-256 provenance hashes."),
            ("Outcome feedback and future confidence", "Verified outcomes are compared with predictions. Source directional-alignment history updates a Beta(2,2) posterior used in later runs."),
            ("Audit trail and error attribution", "SQLite stores immutable-per-trace decision records, feedback, false-positive/false-negative labels and operational events."),
        ]
        st.table(pd.DataFrame(mapping, columns=["SpectoV requirement", "Implementation in this build"]))
        st.markdown("#### FlytBase feedback translated into engineering work")
        st.markdown("""
        The following is a project-alignment summary of the feedback shared in the earlier conversation, not a verbatim quotation from FlytBase.

        **Strengths they recognised:** delegated tools, retrieval, memory, review steps and human approval.

        **Gaps they highlighted:** evidence of production deployment, measurable outcomes, monitoring, failure recovery/ownership at scale, and a stronger connection between the system and specific shipped users or use cases.

        **How this build addresses those gaps:**
        - Deployment: Streamlit launch path, Dockerfile, Streamlit Cloud instructions and persistent-storage caveats.
        - Measurement: repeatable synthetic benchmark with decision coverage, selective accuracy, precision/recall counts and latency.
        - Monitoring: operational event log, runtime metrics, database health and error events.
        - Failure recovery: validation, safe error handling, review gates, idempotent feedback and SQLite integrity check.
        - Ownership: runbook, pilot plan, evaluation record template and incident/postmortem template.

        **Still requiring real-world execution:** public deployment, real user/pilot usage, representative dataset evaluation, backup/restore rehearsal, and evidence collected from actual operational incidents. The code cannot honestly claim these have happened until you perform and document them.
        """)
        st.markdown("#### Confidence method")
        st.latex(r"C = 100(0.25K + 0.30M + 0.20R + 0.15V + 0.10D) - P_c - P_m")
        st.write("K = directional evidence coverage; M = decision margin; R = mean effective source reliability; V = evidence volume factor; D = source diversity factor; P_c = conflict penalty; P_m = missing-coverage penalty. This is a heuristic score, not a probability.")
        st.markdown("#### Hard limitations")
        st.warning("The current build is a deterministic and explainable prototype. It does not use a semantic contradiction model or an external LLM. The synthetic benchmark is not a customer pilot. SQLite is appropriate for a single-instance demo; multi-user production needs managed PostgreSQL, authentication, access control, encryption, backups and retention policy.")
        st.markdown("#### Submission / demo checklist")
        st.markdown("""
        - Run the benchmark and save its report.
        - Create one clean approval, one rejection, one conflict, one missing-information case and record verified outcomes where available.
        - Show a machine-readable trace and evidence graph.
        - Demonstrate false-positive / false-negative / unresolved-review attribution.
        - Show that source reliability changes only after feedback and that duplicate feedback is blocked.
        - Deploy the app and test it in a fresh browser session.
        - Record genuine pilot usage and operational metrics; do not present synthetic records as real users or production evidence.
        """)

    st.divider()


try:
    storage.init_db()
    render_page()
except (sqlite3.Error, OSError, ValueError) as exc:
    event_log("workspace_error", page=page, error_type=type(exc).__name__)
    st.error("The workspace could not complete this operation. Check storage health and retry.")
