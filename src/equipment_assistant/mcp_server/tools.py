"""Declare the authenticated equipment booking MCP tools."""

import logging
from time import perf_counter

from fastmcp import FastMCP

from equipment_assistant.booking import (
    cancel_reservation as cancel_booking,
    check_availability as check_booking,
    create_reservation as create_booking,
    get_reservation as get_booking,
    list_equipment as read_equipment,
    list_reservations as read_reservations,
    modify_reservation as modify_booking,
)

server = FastMCP("equipment-booking")
logger = logging.getLogger(__name__)


def result(operation, *args, **kwargs):
    """Return booking errors as structured MCP results."""
    started_at = perf_counter()
    tool_name = operation.__name__
    try:
        response = {"ok": True, **operation(*args, **kwargs)}
        logger.info(
            "MCP tool completed",
            extra={"event": "mcp.tool.completed", "tool_name": tool_name,
                   "outcome": "success", "duration_ms": round(
                       (perf_counter() - started_at) * 1000, 2)},
        )
        return response
    except ValueError as exc:
        logger.warning(
            "MCP tool rejected the request",
            extra={"event": "mcp.tool.completed", "tool_name": tool_name,
                   "outcome": "rejected", "error_type": type(exc).__name__,
                   "duration_ms": round((perf_counter() - started_at) * 1000, 2)},
        )
        return {"ok": False, "error": str(exc)}
    except Exception as exc:
        logger.error(
            "MCP tool failed unexpectedly",
            extra={"event": "mcp.tool.completed", "tool_name": tool_name,
                   "outcome": "error", "error_type": type(exc).__name__,
                   "duration_ms": round((perf_counter() - started_at) * 1000, 2)},
        )
        raise


@server.tool(
    name="check_availability",
    description="Check if equipment is free during a timezone-aware interval.",
    tags={"availability", "read"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def check_availability(equipment_name_or_id: str, start_at: str, end_at: str) -> dict:
    """Check whether equipment is free for a timezone-aware interval."""
    return result(check_booking, equipment_name_or_id, start_at, end_at)


@server.tool(
    name="create_reservation", description="Reserve equipment after the user approves the details.",
    tags={"reservation", "write"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def create_reservation(
    equipment_id: str, requester_name: str, start_at: str, end_at: str,
    requester_contact: str | None = None, purpose: str | None = None,
) -> dict:
    """Create a confirmed reservation after caller approval."""
    return result(create_booking, equipment_id, requester_name, start_at, end_at,
                  requester_contact, purpose)


@server.tool(
    name="get_reservation", description="Find a reservation by ID and requester's name.",
    tags={"reservation", "read"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def get_reservation(reservation_id: str, requester_name: str) -> dict:
    """Retrieve a reservation after verifying the requester's name."""
    return result(get_booking, reservation_id, requester_name)


@server.tool(
    name="modify_reservation", description="Change an active reservation after user approval.",
    tags={"reservation", "write"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def modify_reservation(reservation_id: str, requester_name: str, changed_fields: dict) -> dict:
    """Modify an active reservation after approval and requester verification."""
    return result(modify_booking, reservation_id, changed_fields, requester_name)


@server.tool(
    name="cancel_reservation", description="Cancel a reservation after the user approves it.",
    tags={"reservation", "write"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def cancel_reservation(reservation_id: str, requester_name: str) -> dict:
    """Cancel a reservation after approval and requester verification."""
    return result(cancel_booking, reservation_id, requester_name)


@server.tool(
    name="list_equipment", description="Search inventory by optional text, category, and location.",
    tags={"equipment", "read"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def list_equipment(
    search: str | None = None, category: str | None = None,
    location: str | None = None, active_only: bool = True, limit: int = 100, offset: int = 0,
) -> dict:
    """Read filtered equipment inventory with bounded pagination."""
    return result(read_equipment, search, category, location, active_only, limit, offset)


@server.tool(
    name="list_reservations",
    description="List reservations with optional equipment, status, date, and requester filters.",
    tags={"reservation", "read"}, meta={"version": "1.0", "service": "equipment-booking"},
)
def list_reservations(
    equipment_id: str | None = None, status: str | None = None,
    start_from: str | None = None, end_before: str | None = None,
    requester_name: str | None = None, limit: int = 100, offset: int = 0,
) -> dict:
    """Read reservations with optional filters for the protected dashboard."""
    return result(read_reservations, equipment_id, status, start_from, end_before,
                  requester_name, limit, offset)
