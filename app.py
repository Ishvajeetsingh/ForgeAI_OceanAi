"""ForgeAI maritime operations console."""
import html
import json
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="ForgeAI | Operations Console", page_icon="⚓", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
:root{--ink:#0b1520;--navy:#111e2c;--slate:#26384a;--muted:#637487;--line:#d7e0e7;--paper:#f4f7f8;--sky:#0ea5e9;--teal:#14b8a6}
html,body,[class*="css"]{font-family:'Manrope',sans-serif;color:var(--ink)}.stApp{background:linear-gradient(180deg,#edf3f5 0%,#f7f9fa 240px,#f7f9fa 100%)}
header[data-testid="stHeader"]{background:transparent}.block-container{max-width:1440px;padding-top:1.25rem;padding-bottom:3rem}
.topbar{background:var(--ink);color:#eef5f7;border:1px solid #263747;border-radius:14px;padding:18px 24px;margin-bottom:24px;display:flex;align-items:center;justify-content:space-between;box-shadow:0 12px 26px #0b15201f}
.brand{font-weight:800;font-size:1.18rem;letter-spacing:.13em}.brand small{display:block;color:#91a5b6;font:500 .66rem 'DM Mono',monospace;letter-spacing:.16em;margin-top:4px}
.topmeta{display:flex;gap:22px;align-items:center;color:#c5d3dc;font:500 .72rem 'DM Mono',monospace}.status-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--teal);margin-right:8px;box-shadow:0 0 0 4px #14b8a61f}
.eyebrow{color:#0f766e;font:600 .68rem 'DM Mono',monospace;letter-spacing:.16em;text-transform:uppercase}h1,h2,h3{letter-spacing:-.035em}h1{color:var(--ink);font-weight:800}
[data-testid="stTabs"] button{color:#526579;font-weight:700}[data-testid="stTabs"] button[aria-selected="true"]{color:#075985}[data-testid="stTabs"] [data-baseweb="tab-highlight"]{background:var(--teal);height:3px}
.metric-card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 18px;min-height:104px;box-shadow:0 3px 10px #0f203008}.metric-label{color:#627488;font:600 .68rem 'DM Mono',monospace;text-transform:uppercase;letter-spacing:.1em}.metric-value{color:var(--ink);font-size:1.8rem;font-weight:800;margin-top:5px}.metric-note{color:#8393a2;font-size:.75rem;margin-top:2px}
.answer-card{background:#fff;border:1px solid var(--line);border-left:4px solid var(--teal);border-radius:12px;padding:20px 22px}.answer-label{color:#0f766e;font:600 .68rem 'DM Mono',monospace;letter-spacing:.12em;text-transform:uppercase;margin-bottom:8px}.answer-text{font-size:1.04rem;line-height:1.7;color:#182b3d}
.pill{display:inline-block;border:1px solid #cbd8df;background:#f4f8f9;color:#31485b;border-radius:999px;padding:5px 10px;margin:3px 5px 3px 0;font:500 .72rem 'DM Mono',monospace}.pill-teal{border-color:#99ded4;background:#eaf8f5;color:#0f766e}.pill-sky{border-color:#b6dff0;background:#edf8fd;color:#075985}
.stButton>button{border-radius:8px;border:1px solid #0b7285;background:#0b7285;color:#fff;font-weight:700;padding:.55rem 1rem}.stButton>button:hover{background:#075a69;border-color:#075a69;color:#fff}
div[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:10px;overflow:hidden}div[data-testid="stExpander"]{border:1px solid var(--line);border-radius:9px;background:#fff}.section-note{color:#687b8d;font-size:.88rem;line-height:1.6}
@media(max-width:800px){.topbar{align-items:flex-start;gap:15px;flex-direction:column}.topmeta{flex-wrap:wrap;gap:12px}}
</style>""", unsafe_allow_html=True)

try:
    from forgeai.config import FORGEAI_MODEL
except Exception:
    FORGEAI_MODEL = "NVIDIA endpoint"

st.markdown(f'<div class="topbar"><div class="brand">FORGEAI<small>MARITIME ENGINEERING SYSTEMS</small></div><div class="topmeta"><span><i class="status-dot"></i>PIPELINE READY</span><span>MODEL&nbsp; {html.escape(FORGEAI_MODEL)}</span><span>RAG&nbsp; / &nbsp;TOOLS&nbsp; / &nbsp;EVALUATION</span></div></div>', unsafe_allow_html=True)
factory, live, score = st.tabs(["Agent Factory", "Live Agent", "Scorecard"])


def pill(label: str, theme: str = "") -> str:
    return f'<span class="pill {theme}">{html.escape(str(label))}</span>'


with factory:
    st.markdown('<div class="eyebrow">01 / Configure and build</div>', unsafe_allow_html=True)
    st.title("Agent Factory")
    st.markdown('<p class="section-note">Build a document-grounded operations agent. The pipeline evaluates retrieval, tool use, citations, and refusal behavior against the supplied corpus.</p>', unsafe_allow_html=True)
    with st.container(border=True):
        left, right = st.columns([1.2, 1])
        with left:
            brief = st.text_area("Agent brief", placeholder="Describe operational scope, sources of truth, and supported tasks.", height=130)
        with right:
            docs_dir = st.text_input("Source documents", placeholder="demos/demo1_hr_policy/docs")
            unattended = st.toggle("Unattended build", value=False)
            st.caption("PDF · CSV · Markdown · text")
        if st.button("Build agent", type="primary"):
            if not brief.strip() or not docs_dir.strip():
                st.error("Provide an agent brief and source documents directory.")
            elif not Path(docs_dir).exists():
                st.error("The source directory does not exist.")
            else:
                with st.status("Running intake, generation, and evaluation…", expanded=True) as status:
                    try:
                        import cli
                        cli.cmd_build_simple(brief.strip(), docs_dir.strip(), unattended)
                        status.update(label="Build complete", state="complete", expanded=False)
                        st.success("Agent artifacts are ready.")
                    except Exception as exc:
                        status.update(label="Build failed", state="error", expanded=True)
                        st.exception(exc)


with live:
    st.markdown('<div class="eyebrow">02 / Operational assistant</div>', unsafe_allow_html=True)
    st.title("Live Agent")
    options: list[str] = []
    paths: dict[str, Path] = {}
    for label, folder in (("HR Policy", "demo1_output"), ("Marine Spares", "demo2_output")):
        path = Path(folder) / "agent_definition.json"
        if path.exists():
            name = f"{label} · {folder}"
            options.append(name)
            paths[name] = path
    current = Path("agent_definition.json")
    if current.exists():
        options.append("Current workspace agent")
        paths[options[-1]] = current
    custom = st.text_input("Custom agent definition", placeholder="path/to/agent_definition.json", key="custom_agent_path")
    if custom and Path(custom).is_file():
        name = f"Custom · {Path(custom).name}"
        options.append(name)
        paths[name] = Path(custom)
    if not options:
        st.info("No built agents found. Create one in Agent Factory or select a custom definition.")
    else:
        selected = st.selectbox("Active agent", options)
        try:
            agent_def = json.loads(paths[selected].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            agent_def = {}
            st.error(f"Could not read the selected agent definition: {exc}")
        if agent_def:
            tools = agent_def.get("enabled_tools", [])
            default_docs = agent_def.get("default_docs_dir", "")
            info_a, info_b = st.columns([1, 2])
            with info_a:
                st.markdown("**Enabled tools · read only**")
                st.markdown("".join(pill(t, "pill-teal") for t in tools) or pill("No tools enabled"), unsafe_allow_html=True)
            with info_b:
                st.markdown("**Knowledge source**")
                st.markdown(pill(default_docs, "pill-sky"), unsafe_allow_html=True)
                st.caption(f"Definition: {paths[selected]}")
            docs_live = st.text_input("Documents directory", value=default_docs, key="live_docs_dir")
            query = st.text_area("Operational question", placeholder="Ask about documented policy, inventory, or operating conditions…", height=90)
            if st.button("Run query", type="primary"):
                if not query.strip() or not docs_live.strip():
                    st.error("Enter a question and documents directory.")
                else:
                    with st.spinner("Retrieving evidence and running enabled tools…"):
                        try:
                            from forgeai.runner import run_retrieval_and_tools
                            st.session_state["last_live_result"] = run_retrieval_and_tools(query.strip(), agent_def, docs_live.strip())
                            st.session_state["last_live_query"] = query.strip()
                        except Exception as exc:
                            st.session_state.pop("last_live_result", None)
                            st.exception(exc)
            result = st.session_state.get("last_live_result")
            if result:
                st.markdown("---")
                state_label = "Refused · outside loaded scope" if result.get("refused") else "Grounded response"
                st.markdown(f'<div class="eyebrow">{state_label}</div>', unsafe_allow_html=True)
                safe_answer = html.escape(str(result.get("answer", ""))).replace("\n", "<br>")
                st.markdown(f'<div class="answer-card"><div class="answer-label">Answer</div><div class="answer-text">{safe_answer}</div></div>', unsafe_allow_html=True)
                cite_col, trace_col, confidence_col = st.columns([1.2, 1.2, .7])
                with cite_col:
                    st.markdown("**Sources**")
                    st.markdown("".join(pill(c, "pill-sky") for c in result.get("citations", [])) or "No source files cited.", unsafe_allow_html=True)
                with trace_col:
                    st.markdown("**Tool trace**")
                    st.markdown("".join(pill(t, "pill-teal") for t in result.get("used_tools", [])) or "No tools used.", unsafe_allow_html=True)
                    if result.get("tool_outputs"):
                        st.json(result["tool_outputs"], expanded=False)
                with confidence_col:
                    st.metric("Confidence", f'{float(result.get("confidence", 0)):.0%}')
                with st.expander("Raw response JSON"):
                    st.json(result, expanded=True)


with score:
    st.markdown('<div class="eyebrow">03 / Evaluation review</div>', unsafe_allow_html=True)
    st.title("Scorecard")
    demo = st.radio("Build", ["Demo 1 · HR Policy", "Demo 2 · Marine Spares"], horizontal=True, label_visibility="collapsed")
    output = Path("demo1_output" if demo.startswith("Demo 1") else "demo2_output")
    score_path, log_path = output / "scorecard.json", output / "iteration_logs.json"
    if not score_path.exists() or not log_path.exists():
        st.info("No scorecard artifacts found. Run an evaluation from Agent Factory first.")
    else:
        try:
            scorecard = json.loads(score_path.read_text(encoding="utf-8"))
            logs = json.loads(log_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            st.error(f"Could not load scorecard artifacts: {exc}")
            scorecard, logs = {}, []
        total = max(1, int(scorecard.get("total_questions", 0)))
        passed, failed = int(scorecard.get("passed", 0)), int(scorecard.get("failed", 0))
        metric_cols = st.columns(4)
        metrics = [("PASS RATE", f"{passed / total:.1%}", "Measured final run"), ("PASSED", str(passed), f"of {total} questions"), ("FAILED", str(failed), "Unresolved cases"), ("ITERATIONS", str(len(logs)), "Optimization trace")]
        for col, (label, value, note) in zip(metric_cols, metrics):
            with col:
                st.markdown(f'<div class="metric-card"><div class="metric-label">{label}</div><div class="metric-value">{value}</div><div class="metric-note">{note}</div></div>', unsafe_allow_html=True)
        st.markdown("### Iteration progression")
        st.markdown('<p class="section-note">Pass rate counts cases classified as correct. Retrieval misses remain failures.</p>', unsafe_allow_html=True)
        progress, details = [], []
        for log in logs:
            cases = log.get("eval_results", [])
            correct = sum(1 for case in cases if case.get("failure_type") == "correct")
            measured = correct / len(cases) * 100 if cases else 0.0
            progress.append({"Iteration": f"Iteration {log.get('iteration', '?')}", "Pass rate (%)": measured})
            details.append({"Iteration": f"Iteration {log.get('iteration', '?')}",
                            "Score before (%)": log.get("score_before", measured),
            "Score after (%)": log.get("score_after") if log.get("score_after") is not None else "Not measured",
            "Changed": log.get("what_changed", ""), "Why": log.get("why", ""),
                            "Cases addressed": ", ".join(log.get("addressed_failure_ids", []))})
        if progress:
            import pandas as pd
            st.line_chart(pd.DataFrame(progress).set_index("Iteration"), color="#0ea5e9", height=230)
            st.dataframe(pd.DataFrame(details), hide_index=True, use_container_width=True)
            with st.expander("Case-by-case evaluation results"):
                rows = [{"Iteration": log.get("iteration"), "Case": case.get("case_id"),
                         "Question": case.get("question"), "Classification": case.get("failure_type"),
                         "Judge score": case.get("judge_score")}
                        for log in logs for case in log.get("eval_results", [])]
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        with st.expander("Scorecard JSON"):
            st.json(scorecard, expanded=True)
        report = output / "FINAL_REPORT.md"
        if report.exists():
            st.markdown("### Final report")
            st.code(report.read_text(encoding="utf-8"), language="markdown")
