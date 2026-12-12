"""List reservation records for the protected dashboard."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from equipment_assistant.booking.common import BookingError, parse_timestamp, reservation_dict
from equipment_assistant.db import mcp_session_scope
from equipment_assistant.models import Reservation


def list_reservations(
    equipment_id: str | None = None,
    status: str | None = None,
    start_from: str | None = None,
    end_before: str | None = None,
    requester_name: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """List matching reservations with bounded pagination."""
    page_size, page_offset = min(max(limit, 1), 200), max(offset, 0)
    with mcp_session_scope() as session:
        query = select(Reservation).options(joinedload(Reservation.equipment))
        if equipment_id:
            query = query.where(Reservation.equipment_id == UUID(equipment_id))
        if status:
            if status not in {"confirmed", "cancelled"}:
                raise BookingError("status must be confirmed or cancelled.")
            query = query.where(Reservation.status == status)
        if start_from:
            query = query.where(Reservation.end_at > parse_timestamp(start_from))
        if end_before:
            query = query.where(Reservation.start_at < parse_timestamp(end_before))
        if requester_name:
            query = query.where(Reservation.requester_name.ilike(f"%{requester_name.strip()}%"))
        ordering = query.order_by(Reservation.start_at.desc())
        rows = session.scalars(ordering.limit(page_size).offset(page_offset)).all()
        return {"items": [reservation_dict(row) for row in rows],
                "limit": page_size, "offset": page_offset}
