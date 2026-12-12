"""Render the equipment inventory and reservation dashboard."""

import logging

import streamlit as st

from equipment_assistant.ui.helpers import get_dashboard_data, local_times

logger = logging.getLogger(__name__)


def show_equipment() -> None:
    """Display equipment inventory with search and category filters.

    Fetches equipment from the MCP service and displays matching records in
    a table. Shows an informational message when no equipment matches and
    an error message if the request fails.
    """
    search = st.text_input("Search equipment", key="equipment_search")
    category = st.text_input("Category", key="equipment_category")
    try:
        response = get_dashboard_data("equipment", {
            "search": search or None, "category": category or None,
            "active_only": False, "limit": 100, "offset": 0,
        })
        items = response.get("items", [])
        if items:
            st.dataframe(local_times(items), use_container_width=True, hide_index=True)
        else:
            st.info("No equipment found. Add equipment with the seed/admin command.")
    except Exception as exc:
        logger.error(
            "Equipment inventory request failed",
            extra={"event": "dashboard.equipment.failed", "error_type": type(exc).__name__},
        )
        st.error(f"Could not load equipment: {exc}")


def show_reservations() -> None:
    """Display reservations filtered by status and time range.

    Fetches matching reservations from the MCP service, removes requester
    contact details, and displays the remaining fields in a table. Shows an
    informational message when no reservations match the selected filters.
    """
    status = st.selectbox("Status", ["All", "confirmed", "cancelled"])
    start = st.text_input("Overlaps after (ISO 8601 with timezone)")
    end = st.text_input("Overlaps before (ISO 8601 with timezone)")
    try:
        response = get_dashboard_data("reservations", {
            "status": None if status == "All" else status,
            "start_from": start or None, "end_before": end or None,
            "limit": 100, "offset": 0,
        })
        items = response.get("items", [])
        if items:
            st.dataframe(local_times(items), use_container_width=True, hide_index=True)
        else:
            st.info("No reservations match these filters.")
    except Exception as exc:
        logger.error(
            "Reservation list request failed",
            extra={"event": "dashboard.reservations.failed", "error_type": type(exc).__name__},
        )
        st.error(f"Could not load reservations: {exc}")


def dashboard_page() -> None:
    """Render dashboard tabs for equipment and reservations.

    Displays the inventory and reservation views in separate Streamlit tabs.
    """
    st.title("Equipment and reservations")
    inventory_tab, reservation_tab = st.tabs(["Equipment", "Reservations"])
    with inventory_tab:
        show_equipment()
    with reservation_tab:
        show_reservations()
