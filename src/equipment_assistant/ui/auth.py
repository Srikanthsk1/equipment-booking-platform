"""Conversation state initialization."""

import logging
from uuid import uuid4

import streamlit as st

from equipment_assistant.ui.helpers import get_chat_history
from equipment_assistant.ui.security import decode_thread_token, encode_thread_token

logger = logging.getLogger(__name__)


def initialize_state() -> None:
    """Restore the signed thread, chat history, and pending approval state."""
    if "thread_id" not in st.session_state:
        thread_id = decode_thread_token(st.query_params.get("conversation", ""))
        st.session_state.thread_id = thread_id or str(uuid4())
        st.query_params["conversation"] = encode_thread_token(st.session_state.thread_id)
    st.session_state.setdefault("chat", None)
    st.session_state.setdefault("pending_approval", None)
    if st.session_state.chat is None:
        restore_history()


def restore_history() -> None:
    """Load checkpointed chat messages into Streamlit session state."""
    try:
        state = get_chat_history(st.session_state.thread_id)
        st.session_state.pending_approval = state["pending_approval"]
        st.session_state.chat = state["messages"]
    except Exception as exc:
        logger.error(
            "Conversation history restore failed",
            extra={"event": "conversation.history.restore_failed",
                   "thread_id": st.session_state.thread_id,
                   "error_type": type(exc).__name__},
        )
        st.session_state.chat = []
