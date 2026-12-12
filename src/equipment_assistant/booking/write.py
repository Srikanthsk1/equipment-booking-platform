"""Create and update reservations with database constraint handling."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from equipment_assistant.booking.common import (
    BookingError, find_equipment, parse_timestamp, reservation_dict, validate_interval,
)
from equipment_assistant.booking.changes import (
    apply_reservation_changes, validate_changed_fields,
)
from equipment_assistant.db import mcp_session_scope
from equipment_assistant.models import Reservation


def create_reservation(
    equipment_id: str,
    requester_name: str,
    start_at: str,
    end_at: str,
    requester_contact: str | None = None,
    purpose: str | None = None,
) -> dict[str, Any]:
    """Create a confirmed reservation for active equipment."""
    start, end = parse_timestamp(start_at), parse_timestamp(end_at)
    validate_interval(start, end)
    try:
        with mcp_session_scope() as session:
            equipment = find_equipment(session, equipment_id)
            if not equipment.is_active:
                raise BookingError("Equipment is inactive and cannot be reserved.")
            name = requester_name.strip()
            if not name:
                raise BookingError("requester_name is required.")
            row = Reservation(
                equipment_id=equipment.id, requester_name=name,
                requester_contact=requester_contact, start_at=start, end_at=end,
                purpose=purpose, status="confirmed",
            )
            session.add(row)
            session.flush()
            session.refresh(row)
            session.refresh(equipment)
            return {"ok": True, "reservation": reservation_dict(row)}
    except IntegrityError as exc:
        if "ex_reservation_no_overlap" in str(exc.orig):
            raise BookingError(
                "This equipment already has a reservation overlapping that interval."
            ) from exc
        raise


def modify_reservation(
    reservation_id: str, changed_fields: dict[str, Any], requester_name: str
) -> dict[str, Any]:
    """Update an active reservation after verifying its requester."""
    validate_changed_fields(changed_fields)
    try:
        with mcp_session_scope() as session:
            query = select(Reservation).options(joinedload(Reservation.equipment))
            row = session.scalar(query.where(
                Reservation.id == UUID(reservation_id)
            ).with_for_update(of=Reservation))
            if row is None or row.status != "confirmed":
                raise BookingError("Active reservation was not found.")
            if row.requester_name.casefold() != requester_name.strip().casefold():
                raise BookingError("Requester name does not match this reservation.")
            apply_reservation_changes(row, changed_fields, session)
            session.flush()
            session.refresh(row)
            return {"ok": True, "reservation": reservation_dict(row)}
    except IntegrityError as exc:
        if "ex_reservation_no_overlap" in str(exc.orig):
            raise BookingError(
                "The updated reservation conflicts with another active reservation."
            ) from exc
        raise
