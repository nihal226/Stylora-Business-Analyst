
"""STYLORA IQ AI Business Analyst page."""

import streamlit as st

from stylora_iq.ai_analyst.agent import BusinessAnalystAgent
from stylora_iq.ai_analyst.config import AISettings
from stylora_iq.ai_analyst.ollama_client import OllamaClient
from stylora_iq.ai_analyst.tools import (
    AnalyticsTools,
    MultiBranchAnalyticsTools,
)

from dashboard.data_access import get_active_branches
from dashboard.pages._context import get_page_context


CHAT_KEY = "_ai_analyst_messages"
SCOPE_KEY = "_ai_analyst_scope"

SUGGESTED_QUESTIONS = [
    "Analyze my revenue performance.",
    "Which services are most popular?",
    "How can I improve customer retention?",
    "Which customer segments need attention?",
    "What are the major business trends?",
    "How can I improve overall business performance?",
]
MULTI_BRANCH_QUESTIONS = [
    "Compare the financial performance of all branches.",
    "Which branch generates the highest revenue?",
    "Which branch has the highest average bill value?",
    "Which branches need more business attention?",
    "Compare revenue growth across all branches.",
    "How can I improve overall business performance?",
]


def render_message(message):

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        if "usage" in message:

            usage = message["usage"]

            with st.expander("Analysis details"):

                cols = st.columns(3)

                cols[0].metric(
                    "LLM calls",
                    usage["llm_calls"],
                )

                cols[1].metric(
                    "Tool calls",
                    usage["tool_calls"],
                )

                cols[2].metric(
                    "Tokens",
                    usage["total_tokens"],
                )

                tools = usage["tools_used"]

                if tools:
                    st.caption(
                        "Tools used: " + ", ".join(tools)
                    )

                st.caption(
                    "Status: "
                    + (
                        "Completed"
                        if usage["completed"]
                        else "Incomplete"
                    )
                )


def main() -> None:

    st.title("AI Business Analyst")

    st.caption(
        "Business insights, analytical reasoning "
        "and actionable recommendations."
    )

    filters = st.session_state.get("_active_filters")

    if filters is None:
        st.warning("Please select your reporting filters.")
        return

    st.caption(
    "Powered by Qwen 3.5 9B | Local Ollama | "
    "No cloud API charges"
    )

    st.warning(
        "AI-generated insights may contain inaccuracies. "
        "Verify important figures using the analytics dashboard."
    )

    reporting_scope = st.radio(
        "Reporting Scope",
        options=["All Branches", "Selected Branch"],
        horizontal=True,
        key="ai_reporting_scope",
    )

    is_multi_branch = reporting_scope == "All Branches"

    if is_multi_branch:

        try:
            config, _ = get_page_context()

            active_branches = get_active_branches(config)

            branch_ids = tuple(
                branch.branch_id
                for branch in active_branches
            )

        except Exception:
            st.error("Branch information could not be loaded.")
            return

        if not branch_ids:
            st.warning("No active branches are available.")
            return

    else:
        branch_ids = (filters.branch_id,)

    scope = (
        reporting_scope,
        branch_ids,
        filters.start_date.isoformat(),
        filters.end_date.isoformat(),
        filters.granularity.value,
    )

    # Reset conversation when reporting scope changes.
    if st.session_state.get(SCOPE_KEY) != scope:
        st.session_state[SCOPE_KEY] = scope
        st.session_state[CHAT_KEY] = []

    if CHAT_KEY not in st.session_state:
        st.session_state[CHAT_KEY] = []

    messages = st.session_state[CHAT_KEY]

    cols = st.columns([1, 2, 1])

    cols[0].metric(
        "Reporting Scope",
        (
            f"All {len(branch_ids)} Branches"
            if is_multi_branch
            else filters.branch_id
        ),
    )

    cols[1].metric(
        "Reporting period",
        (
            f"{filters.start_date:%d %b %Y} - "
            f"{filters.end_date:%d %b %Y}"
        ),
    )

    cols[2].metric(
        "Analysis Type",
        (
            "Comparison"
            if is_multi_branch
            else "Detailed"
        ),
    )

    if st.button(
        "Clear conversation",
        icon=":material/delete:",
    ):
        st.session_state[CHAT_KEY] = []
        st.rerun()

    st.divider()

    suggested_question = None

    if not messages:

        st.subheader("How can I help your business?")

        question_cols = st.columns(2)

        questions = (
            MULTI_BRANCH_QUESTIONS
            if is_multi_branch
            else SUGGESTED_QUESTIONS
        )

        for index, question in enumerate(questions):
            with question_cols[index % 2]:

                if st.button(
                    question,
                    key=f"ai_question_{index}",
                    width="stretch",
                ):
                    suggested_question = question

    for message in messages:
        render_message(message)

    typed_question = st.chat_input(
        "Ask a question about your business...",
        max_chars=2000,
    )

    question = typed_question or suggested_question

    if not question:
        return

    question = question.strip()

    if not question:
        return

    # Keep history separate from the current question.
    history = [
        {
            "role": message["role"],
            "content": message["content"],
        }
        for message in messages
    ]

    messages.append({
        "role": "user",
        "content": question,
    })

    try:

        with st.spinner("Processing your question..."):

            settings = AISettings.from_environment()

            if is_multi_branch:

                analytics_tools = MultiBranchAnalyticsTools(
                    branch_ids=branch_ids,
                )

            else:

                analytics_tools = AnalyticsTools(
                    branch_id=filters.branch_id,
                )

            agent = BusinessAnalystAgent(
                llm=OllamaClient(settings),
                analytics_tools=analytics_tools,
                settings=settings,
            )

            response = agent.ask(
                question=question,
                start_date=filters.start_date,
                end_date=filters.end_date,
                history=history,
            )

        messages.append({
            "role": "assistant",
            "content": response.answer,
            "usage": {
                "llm_calls": response.llm_calls,
                "tool_calls": response.tool_calls,
                "total_tokens": response.usage.total_tokens,
                "tools_used": response.tools_used,
                "completed": response.completed,
            },
        })

    except Exception:

        messages.append({
            "role": "assistant",
            "content": (
                "The request could not be completed. "
                "Please try again."
            ),
        })

    # Bound session history to the latest 40 messages.
    st.session_state[CHAT_KEY] = messages[-40:]

    st.rerun()


main()
