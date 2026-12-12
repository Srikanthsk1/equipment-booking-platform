"""Shared booking validation and serialization helpers."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from equipment_assistant.models import Equipment, Reservation


class BookingError(ValueError):
    """A user-facing booking rule or lookup failure."""


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO 8601 timestamp with an offset and normalize it to UTC."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BookingError("Timestamp must be ISO 8601 and include a timezone offset.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BookingError("Timestamp must include a timezone offset, for example +05:30 or Z.")
    return parsed.astimezone(UTC)


def validate_interval(start: datetime, end: datetime) -> None:
    """Reject zero length or backwards booking intervals."""
    if start >= end:
        raise BookingError("start_at must be earlier than end_at.")


def find_equipment(session: Session, equipment_name_or_id: str) -> Equipment:
    """Find equipment by exact name or UUID, rejecting missing and ambiguous names."""
    query = select(Equipment)
    try:
        equipment_id = UUID(equipment_name_or_id)
    except ValueError:
        query = query.where(Equipment.name.ilike(equipment_name_or_id.strip()))
    else:
        query = query.where(Equipment.id == equipment_id)
    matches = session.scalars(query).all()
    if not matches:
        raise BookingError("Equipment was not found.")
    if len(matches) > 1:
        raise BookingError("Equipment name is ambiguous. Use its equipment ID.")
    return matches[0]


def reservation_dict(row: Reservation) -> dict[str, Any]:
    """Convert a reservation model to the MCP response shape."""
    return {
        "reservation_id": str(row.id), "equipment_id": str(row.equipment_id),
        "equipment_name": row.equipment.name, "requester_name": row.requester_name,
        "requester_contact": row.requester_contact, "start_at": row.start_at.isoformat(),
        "end_at": row.end_at.isoformat(), "status": row.status, "purpose": row.purpose,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def equipment_dict(row: Equipment) -> dict[str, Any]:
    """Convert an equipment model to the MCP response shape."""
    return {
        "equipment_id": str(row.id), "name": row.name, "category": row.category,
        "description": row.description, "location": row.location, "is_active": row.is_active,
    }
