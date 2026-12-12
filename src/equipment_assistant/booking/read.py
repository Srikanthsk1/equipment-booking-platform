"""Read inventory, availability, and reservation data."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from equipment_assistant.booking.common import (
    BookingError, equipment_dict, find_equipment, parse_timestamp, reservation_dict,
    validate_interval,
)
from equipment_assistant.db import mcp_session_scope
from equipment_assistant.models import Equipment, Reservation


def list_equipment(
    search: str | None = None,
    category: str | None = None,
    location: str | None = None,
    active_only: bool = True,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """List equipment with optional filters and bounded pagination."""
    page_size, page_offset = min(max(limit, 1), 200), max(offset, 0)
    with mcp_session_scope() as session:
        query = select(Equipment)
        if active_only:
            query = query.where(Equipment.is_active.is_(True))
        for field, value in ((Equipment.name, search), (Equipment.category, category),
                             (Equipment.location, location)):
            if value:
                query = query.where(field.ilike(f"%{value.strip()}%"))
        rows = session.scalars(
            query.order_by(Equipment.name).limit(page_size).offset(page_offset)
        ).all()
        return {"items": [equipment_dict(row) for row in rows],
                "limit": page_size, "offset": page_offset}


def check_availability(
    equipment_name_or_id: str, start_at: str, end_at: str
) -> dict[str, Any]:
    """Check for confirmed reservations that overlap the requested interval."""
    start, end = parse_timestamp(start_at), parse_timestamp(end_at)
    validate_interval(start, end)
    with mcp_session_scope() as session:
        equipment = find_equipment(session, equipment_name_or_id)
        if not equipment.is_active:
            return {"available": False, "reason": "Equipment is inactive.",
                    "equipment": equipment_dict(equipment)}
        query = select(Reservation).options(joinedload(Reservation.equipment)).where(
            Reservation.equipment_id == equipment.id,
            Reservation.status == "confirmed",
            Reservation.start_at < end,
            Reservation.end_at > start,
        ).order_by(Reservation.start_at)
        conflicts = session.scalars(query).all()
        return {
            "available": not conflicts, "equipment": equipment_dict(equipment),
            "start_at": start.isoformat(), "end_at": end.isoformat(),
            "conflicts": [{"start_at": row.start_at.isoformat(),
                           "end_at": row.end_at.isoformat()} for row in conflicts],
        }


def get_reservation(
    reservation_id: str, requester_name: str | None = None
) -> dict[str, Any]:
    """Get a reservation, optionally verifying the requester's name."""
    with mcp_session_scope() as session:
        query = select(Reservation).options(joinedload(Reservation.equipment))
        row = session.scalar(query.where(Reservation.id == UUID(reservation_id)))
        if row is None:
            raise BookingError("Reservation was not found.")
        if requester_name and row.requester_name.casefold() != requester_name.strip().casefold():
            raise BookingError("Requester name does not match this reservation.")
        return {"reservation": reservation_dict(row)}


