"""Render the chat experience and explicit reservation approvals."""

import logging

import streamlit as st

from equipment_assistant.ui.helpers import settings, stream_chat_api

logger = logging.getLogger(__name__)


def resume_action(decision: bool) -> None:
    """Resume a paused reservation write after the user's decision."""
    try:
        result = stream_chat_api(st.session_state.thread_id, resume=decision)
        st.session_state.pending_approval = result.get("pending_approval")
        answer = result.get("assistant_message", "")
        if answer:
            st.session_state.chat.append({"role": "assistant", "content": answer})
    except Exception as exc:
        logger.error(
            "Reservation approval action failed",
            extra={"event": "conversation.approval.failed", "thread_id": st.session_state.thread_id,
                   "error_type": type(exc).__name__},
        )
        st.session_state.pending_approval = None
        st.session_state.chat.append({
            "role": "assistant", "content": f"I could not complete that action: {exc}"
        })


def show_approval() -> bool:
    """Render pending approval controls and handle the selected decision."""
    pending = st.session_state.pending_approval
    if not pending:
        return False
    st.warning(pending.get("message", "This action needs your confirmation."))
    left, right = st.columns(2)
    with left:
        if st.button("Confirm and continue", type="primary", key="approve_write"):
            resume_action(True)
            st.rerun()
    with right:
        if st.button("Decline", key="decline_write"):
            resume_action(False)
            st.rerun()
    return True


def submit_prompt(prompt: str) -> None:
    """Send a message to FastAPI and stream its response into the chat."""
    st.session_state.chat.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    output: list[str] = []
    try:
        with st.chat_message("assistant"):
            response_area = st.empty()

            def show_token(token: str) -> None:
                output.append(token)
                response_area.markdown("".join(output))

            result = stream_chat_api(
                st.session_state.thread_id, message=prompt, on_token=show_token
            )
            st.session_state.pending_approval = result.get("pending_approval")
            answer = result.get("assistant_message", "")
            answer = answer or "".join(output)
            if answer:
                if "".join(output) != answer:
                    response_area.markdown(answer)
                st.session_state.chat.append({"role": "assistant", "content": answer})
    except Exception as exc:
        logger.error(
            "Chat request failed",
            extra={"event": "conversation.turn.failed", "thread_id": st.session_state.thread_id,
                   "error_type": type(exc).__name__},
        )
        error_message = f"I could not process that request: {exc}"
        st.session_state.chat.append({"role": "assistant", "content": error_message})
        with st.chat_message("assistant"):
            st.error(error_message)
    st.rerun()


def chat_page() -> None:
    """Show conversation history and the chat input."""
    st.title(settings.app_title)
    st.caption(
        "Ask about availability or manage a reservation. Booking facts come from the database."
    )
    for message in st.session_state.chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    if show_approval():
        return
    prompt = st.chat_input("Ask about equipment or a reservation")
    if prompt:
        submit_prompt(prompt)
