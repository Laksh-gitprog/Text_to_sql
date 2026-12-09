"""Streamlit chat UI. Run: streamlit run app.py"""

import pandas as pd
import streamlit as st

from t2s import pipeline
from t2s.llm import RefusalError

st.set_page_config(page_title="Text to SQL", page_icon="🗄️")
st.title("Ask the music store database")
st.caption("Chinook sample DB: artists, albums, tracks, customers, invoices (2009-2013).")

state = st.session_state
state.setdefault("history", [])   # list of dicts rendered in order
state.setdefault("pending", None)  # {"question", "clarify"} while waiting for the user's pick

with st.sidebar:
    allow_clarify = st.toggle("Ask clarifying questions", value=True)
    if st.button("Clear chat"):
        state.history, state.pending = [], None
        st.rerun()


def render(item):
    with st.chat_message(item["role"]):
        if item.get("text"):
            st.markdown(item["text"])
        if item.get("sql"):
            st.code(item["sql"], language="sql")
            if item.get("retried"):
                st.caption("The first query failed and was repaired automatically.")
        if item.get("error"):
            st.error(item["error"])
        elif item.get("columns") is not None:
            st.dataframe(pd.DataFrame(item["rows"], columns=item["columns"]), hide_index=True)
            st.caption(f"{len(item['rows'])} row(s)")


def run_step(question, clarification=None):
    try:
        with st.spinner("Thinking..."):
            result = pipeline.ask(question, clarification, allow_clarify)
    except RefusalError as e:
        state.history.append({"role": "assistant", "error": str(e)})
        return
    if isinstance(result, pipeline.Clarify):
        state.pending = {"question": question, "clarify": result}
        options = "\n".join(f"- {o}" for o in result.options)
        state.history.append({"role": "assistant", "text": f"**{result.question}**\n\n{options}"})
    else:
        state.history.append({"role": "assistant", "sql": result.sql, "columns": result.columns,
                              "rows": result.rows, "error": result.error, "retried": result.retried})


def answer_clarification(choice):
    pending, state.pending = state.pending, None
    state.history.append({"role": "user", "text": choice})
    run_step(pending["question"], (pending["clarify"].question, choice))


for item in state.history:
    render(item)

if state.pending:
    cols = st.columns(len(state.pending["clarify"].options))
    for col, option in zip(cols, state.pending["clarify"].options):
        if col.button(option, use_container_width=True):
            answer_clarification(option)
            st.rerun()

prompt = st.chat_input("Or type your own answer..." if state.pending else "Ask a question about the data")
if prompt:
    if state.pending:
        answer_clarification(prompt)
    else:
        state.history.append({"role": "user", "text": prompt})
        run_step(prompt)
    st.rerun()
