import os
import tempfile
import json
from pathlib import Path
import sqlite3

import pandas as pd
import streamlit as st

import store
from engine import DEFAULT_POLICY, SEVERITIES, assess

st.set_page_config(page_title="TrustChain AI", layout="wide")


def show_trace(trace):
    decision, confidence, conflicts = st.columns(3)
    decision.metric("Decision", trace["decision"])
    confidence.metric("Confidence score", f"{trace['confidence']:.1%}")
    conflicts.metric("Conflict pairs", len(trace["conflicts"]))
    for reason in trace["review_reasons"]:
        st.warning(reason)
    if trace["critical_blockers"]:
        st.text("Blocking evidence · " + ", ".join(trace["critical_blockers"]))
    if trace["missing_categories"]:
        st.text("Missing categories · " + ", ".join(trace["missing_categories"]))
    st.subheader("Evidence graph")
    edges = trace["graph"]["edges"]
    graph = ["digraph { rankdir=LR;", f'decision [shape=box label="{trace["decision"]}"];']
    for edge in edges:
        style = "dashed" if edge["type"] == "conflict" else "solid"
        graph.append(f'{edge["from"]} -> {edge["to"]} [label="{edge["type"]}" style={style}];')
    st.graphviz_chart("\n".join(graph + ["}"]))
    st.subheader("Evidence and provenance")
    st.dataframe(trace["case"]["evidence"], hide_index=True)
    with st.expander("Policy and score breakdown"):
        st.json({"policy": trace["case"]["policy"], "scores": trace["scores"],
                 "prediction": trace["prediction"], "source_history": trace["history_snapshot"]})
    st.download_button("Download audit trace", json.dumps(trace, indent=2),
                       file_name=f"{trace['id']}.json", mime="application/json")


def studio():
    demo = st.toggle("Load software release example")
    seed = json.loads(Path(__file__).with_name("demo.json").read_text()) if demo else {
        "subject": "", "question": "", "policy": {}, "evidence": [],
    }
    policy = DEFAULT_POLICY | seed["policy"]
    with st.form(f"case_{demo}"):
        left, right = st.columns(2)
        subject = left.text_input("Case title", seed["subject"])
        question = right.text_input("Decision question", seed["question"])
        st.subheader("Evidence")
        st.caption("Use the same topic for assertions about the same issue. Include a source and a record reference for each item.")
        columns = ["claim", "topic", "category", "source", "reference", "stance", "severity", "reliability"]
        frame = pd.DataFrame(seed["evidence"], columns=columns).astype(
            {field: str for field in columns if field != "reliability"} | {"reliability": float}
        )
        rows = st.data_editor(frame, num_rows="dynamic", hide_index=True, column_config={
            "stance": st.column_config.SelectboxColumn(options=["support", "oppose", "neutral"], default="support"),
            "severity": st.column_config.SelectboxColumn(options=list(SEVERITIES), default="medium"),
            "reliability": st.column_config.NumberColumn(min_value=0.0, max_value=1.0, default=0.8),
        })
        with st.expander("Decision policy"):
            categories = st.text_input("Required categories (comma separated)", ", ".join(policy["required_categories"]))
            minimum = st.number_input("Minimum directional records", 1, 100, policy["minimum_evidence"])
            margin = st.slider("Minimum margin", 0.0, 1.0, policy["minimum_margin"])
            confidence = st.slider("Minimum confidence score", 0.0, 1.0, policy["minimum_confidence"])
        submitted = st.form_submit_button("Evaluate and save", type="primary")
    if submitted:
        st.session_state.pop("trace", None)
        trace = store.assess_and_save({
            "subject": subject, "question": question, "evidence": rows.to_dict("records"),
            "policy": {"required_categories": [c.strip() for c in categories.split(",") if c.strip()],
                       "minimum_evidence": minimum, "minimum_margin": margin, "minimum_confidence": confidence},
        })
        st.session_state["trace"] = (demo, trace)
    result = st.session_state.get("trace")
    if result and result[0] == demo:
        show_trace(result[1])


def archive():
    entries = store.cases()
    if not entries:
        st.info("Evaluate a case to create its audit trail.")
        return
    labels = {e["id"]: f"{e['subject']} · {e['created_at']} · {e['id'][:8]}" for e in entries}
    selected = st.selectbox("Saved case", list(labels), format_func=labels.__getitem__)
    trace, feedback = store.read(selected)
    st.caption("Trace checksum verified.")
    if st.button("Replay decision"):
        replay = assess(trace["case"], trace["history_snapshot"])
        if all(trace[key] == value for key, value in replay.items()):
            st.success("Replay matched the saved assessment.")
        else:
            st.error("Replay differs from the saved assessment.")
    with st.expander("Outcome feedback", expanded=True):
        if feedback:
            st.json(feedback)
        else:
            with st.form("feedback"):
                actual = st.selectbox("Verified outcome", ["APPROVE", "REJECT"], index=None)
                reference = st.text_input("Outcome reference", placeholder="Ticket, incident or review record")
                submitted = st.form_submit_button("Record outcome")
            if submitted:
                store.record_outcome(selected, actual, reference)
                st.rerun()
    show_trace(trace)


try:
    if os.getenv("TRUSTCHAIN_DEMO") == "1":
        if "_sandbox" not in st.session_state:
            st.session_state["_sandbox"] = tempfile.TemporaryDirectory(prefix="trustchain-")
        store.session_db.set(Path(st.session_state["_sandbox"].name) / "audit.sqlite3")
        st.info("Personal demo session · Use sample evidence only. Download your audit before leaving. Reloading may reset the session.")
    store.initialize()
    st.sidebar.title("TrustChain AI")
    page = st.sidebar.radio("Workspace", ["Decision studio", "Audit and outcomes"])
    st.title(page)
    if page == "Decision studio":
        studio()
    else:
        archive()
except ValueError as exc:
    st.error(str(exc))
except (sqlite3.Error, OSError):
    st.error("Storage is unavailable. Check the database path and retry.")
