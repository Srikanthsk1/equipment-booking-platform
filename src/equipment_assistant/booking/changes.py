"""Validate and apply supported reservation field changes."""

from typing import Any

from sqlalchemy.orm import Session

from equipment_assistant.booking.common import (
    BookingError, find_equipment, parse_timestamp, validate_interval,
)
from equipment_assistant.models import Reservation


def validate_changed_fields(changed_fields: dict[str, Any]) -> None:
    """Reject empty changes and fields that cannot be updated."""
    allowed = {"equipment_id", "start_at", "end_at", "requester_name",
               "requester_contact", "purpose"}
    invalid = set(changed_fields) - allowed
    if invalid or not changed_fields:
        raise BookingError(
            f"Provide supported changed_fields; unsupported: {sorted(invalid)}"
        )


def apply_reservation_changes(
    row: Reservation, changed_fields: dict[str, Any], session: Session
) -> None:
    """Apply equipment, time, and requester changes to a reservation."""
    if "equipment_id" in changed_fields:
        equipment = find_equipment(session, str(changed_fields["equipment_id"]))
        if not equipment.is_active:
            raise BookingError("Equipment is inactive and cannot be reserved.")
        row.equipment = equipment
    for field in ("start_at", "end_at"):
        if field in changed_fields:
            setattr(row, field, parse_timestamp(str(changed_fields[field])))
    validate_interval(row.start_at, row.end_at)
    for field in ("requester_name", "requester_contact", "purpose"):
        if field in changed_fields:
            value = changed_fields[field]
            setattr(row, field, value.strip() if isinstance(value, str) else value)
    if not row.requester_name:
        raise BookingError("requester_name cannot be empty.")
