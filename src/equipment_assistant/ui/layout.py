"""Compose the Streamlit application layout."""

from uuid import uuid4

import streamlit as st

from equipment_assistant.ui.auth import initialize_state
from equipment_assistant.ui.chat import chat_page
from equipment_assistant.ui.dashboard import dashboard_page
from equipment_assistant.ui.helpers import settings
from equipment_assistant.ui.security import encode_thread_token


def show_navigation() -> str:
    """Render sidebar controls and return the selected application page.

    The sidebar shows the current conversation and display timezone, and
    provides a control to start a new conversation.

    Returns:
        The selected page name: "Chat" or "Dashboard".
    """
    with st.sidebar:
        st.header("Navigation")
        page = st.radio("View", ["Chat", "Dashboard"], label_visibility="collapsed")
        st.caption(f"Conversation: {st.session_state.thread_id[:8]}…")
        st.caption(f"Display timezone: {settings.app_timezone}")
        if st.button("New conversation"):
            reset_conversation()
    return page


def reset_conversation() -> None:
    """Start a new conversation and update its signed browser link.

    Replaces the current thread ID, clears chat messages and any pending
    approval, updates the conversation query parameter, and reruns Streamlit.
    """
    st.session_state.thread_id = str(uuid4())
    st.query_params["conversation"] = encode_thread_token(st.session_state.thread_id)
    st.session_state.chat = []
    st.session_state.pending_approval = None
    st.rerun()


def main() -> None:
    """Initialize session state and render the selected page.

    Renders the chat page when Chat is selected; otherwise, displays the
    equipment and reservation dashboard.
    """
    initialize_state()
    if show_navigation() == "Chat":
        chat_page()
    else:
        dashboard_page()
