"""Cancel active reservations."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from equipment_assistant.booking.common import BookingError, reservation_dict
from equipment_assistant.db import mcp_session_scope
from equipment_assistant.models import Reservation


def cancel_reservation(reservation_id: str, requester_name: str) -> dict:
    """Cancel a reservation after verifying its requester's name."""
    with mcp_session_scope() as session:
        query = select(Reservation).options(joinedload(Reservation.equipment))
        row = session.scalar(query.where(
            Reservation.id == UUID(reservation_id)
        ).with_for_update(of=Reservation))
        if row is None:
            raise BookingError("Reservation was not found.")
        if row.requester_name.casefold() != requester_name.strip().casefold():
            raise BookingError("Requester name does not match this reservation.")
        if row.status == "cancelled":
            return {"ok": True, "reservation": reservation_dict(row),
                    "message": "Already cancelled."}
        row.status = "cancelled"
        row.cancelled_at = datetime.now(UTC)
        session.flush()
        session.refresh(row)
        return {"ok": True, "reservation": reservation_dict(row)}
