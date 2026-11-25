import streamlit as st
import json
from pathlib import Path

st.set_page_config(page_title="ForgeAI", layout="wide")

st.title("ForgeAI - Agent Factory")

tab1, tab2, tab3 = st.tabs(["Agent Factory", "Live Agent", "Scorecard"])

with tab1:
    st.header("Agent Factory")
    brief = st.text_area("Brief", placeholder="Enter a one-paragraph brief...")
    docs_dir = st.text_input("Documents Directory", placeholder="path/to/docs")
    unattended = st.checkbox("Unattended Mode", value=False)
    if st.button("Build Agent"):
        if not brief or not docs_dir:
            st.error("Please provide both brief and documents directory.")
        else:
            with st.spinner("Building agent..."):
                import cli
                cli.cmd_build_simple(brief, docs_dir, unattended)

with tab2:
    st.header("Live Agent Chat")
    agent_path = st.text_input("Agent Definition JSON path")
    if agent_path and Path(agent_path).exists():
        with open(agent_path) as f:
            agent_def = json.load(f)
        query = st.text_input("Query")
        if query:
            from forgeai.runner import run_retrieval_and_tools
            result = run_retrieval_and_tools(query, agent_def, agent_path.rsplit("/", 1)[0] if "/" in agent_path else "docs")
            st.write(f"**Answer:** {result['answer']}")
            st.write(f"**Citations:** {result['citations']}")
            st.write(f"**Tools used:** {result['used_tools']}")
            st.write(f"**Confidence:** {result['confidence']}")

with tab3:
    st.header("Evaluation Scorecard")
    scorecard_path = st.text_input("Scorecard JSON path")
    report_path = st.text_input("Final Report MD path")
    if scorecard_path and Path(scorecard_path).exists():
        with open(scorecard_path) as f:
            st.json(json.load(f))
    if report_path and Path(report_path).exists():
        st.markdown(Path(report_path).read_text())