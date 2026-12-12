# Booking design

## 4. Main user flows

### Availability check

1. User asks whether an item is available for a date and time range.
2. The assistant identifies the equipment and requested interval. If a required value is missing or ambiguous, it asks a follow-up question.
3. The availability tool validates the interval and queries active reservations in the database.
4. The assistant reports available or unavailable and, when useful, gives conflicting time details.

### Create reservation

1. Collect equipment, start and end time, and the required requester details.
2. Present the interpreted booking details and ask the user to confirm before creating the reservation.
3. In a database transaction, verify the equipment exists and is bookable, check for overlap, then insert the reservation.
4. Return a reservation identifier and confirmed details only after the transaction succeeds. If a conflict exists, report it without creating a reservation.

### Retrieve reservation

1. Collect a reservation identifier or another supported lookup key.
2. Fetch the persisted record and show its status and booking details.
3. Avoid exposing another user's personal information where access rules do not permit it.

### Modify reservation

1. Identify the reservation and collect the requested changes.
2. Summarize the changes and ask for confirmation.
3. Within a transaction, verify that the reservation can be changed, check the new interval against other active reservations, and update it.
4. Return the updated persisted record or explain the conflict.

### Cancel reservation

1. Identify the reservation and confirm the cancellation.
2. Mark it cancelled in the database (retain the record for history rather than deleting it).
3. Return the cancellation result. A cancelled reservation no longer blocks availability.

## 5. Booking and time rules

- Store timestamps consistently in UTC; display them in the user's configured/local time zone and state that zone in confirmations.
- Require a valid start time earlier than the end time. Reject missing, malformed, or unsupported time ranges and ask for clarification where appropriate.
- Treat booking intervals as half-open ranges: `[start, end)`. A booking ending at 11:00 does not conflict with one starting at 11:00.
- Two active reservations for the same equipment overlap when `existing.start < requested.end` and `existing.end > requested.start`.
- Only active reservations block availability. Cancelled reservations remain available for audit/history and do not block.
- Enforce the overlap rule inside a transaction, not only in an earlier availability query, so simultaneous requests cannot double-book equipment. Use a PostgreSQL exclusion constraint on equipment and time range where supported, or an equivalent transaction-safe locking strategy.
- Re-check availability when creating or modifying a booking; an earlier availability response is not a guarantee that the slot remains free.
- Define any extra policies (for example, lead time, maximum duration, operating hours, or requester authentication) explicitly before implementation if the assignment or deployment requires them.

## 6. Proposed data model

### `equipment`

- `id`: primary key
- `name`: required display name
- `category`: optional grouping
- `description`: optional details
- `location`: optional storage/location information
- `is_active`: whether it can currently be reserved
- `created_at`, `updated_at`

### `reservations`

- `id`: primary key / public reservation identifier
- `equipment_id`: foreign key to equipment
- `requester_name`: required requester display name (or account reference if authentication is introduced)
- `requester_contact`: optional contact field, with appropriate privacy handling
- `start_at`, `end_at`: reservation interval stored as timezone-aware timestamps
- `status`: `confirmed` or `cancelled` (extend only if a real workflow needs more states)
- `purpose`: optional reason for the booking
- `created_at`, `updated_at`, `cancelled_at`

Add indexes for equipment and reservation time/status queries. Add database constraints for required values and valid intervals. Decide whether users can see or modify reservations based on the access model before enabling public deployment.

## 7. Tool interface for the LLM

Expose a small, explicit set of MCP tools with typed schemas and clear descriptions. LangGraph makes these tools available to the model and controls when a proposed call is executed; the MCP server performs the actual work and returns structured data.

| Tool                                                                               | Purpose and typical arguments                                                                                                                                                                  | Expected result and important behavior                                                                                                                                                                                                                                                                                                                          |
| ---------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `check_availability(equipment_name_or_id, start_at, end_at)`                     | Check whether one equipment item is free for the requested interval. Accept a stable ID or a name that can be resolved unambiguously, plus start and end timestamps.                           | Return the resolved equipment, normalized interval, availability, and useful conflicting reservation details when allowed. Reject invalid intervals. This is a read; its result can become stale, so create and modify must check again during the write transaction.                                                                                           |
| `create_reservation(equipment_id, requester_name, start_at, end_at, requester_contact?, purpose?)` | Create a booking for a specific item and time range. Requester name is required; contact and purpose are optional. | Re-check that equipment is active and the interval has no overlap, then insert within a transaction. Return the persisted reservation ID and details only after commit. Return a structured conflict or validation error without inserting if the request cannot be completed. The assistant must first summarize the interpreted details and get confirmation. |
| `get_reservation(reservation_id, requester_name)` | Retrieve one persisted reservation by its identifier and verify the requester name. | Return the reservation's equipment, interval, status, purpose, and requester details for a matching requester. Return a not-found or requester-mismatch result otherwise. The current name check is a single-organization baseline, not strong identity verification. |
| `modify_reservation(reservation_id, requester_name, changed_fields)` | Change supported fields on an existing reservation after verifying requester name. `changed_fields` contains only allowed changes, such as equipment, start/end time, requester details, or purpose. | Validate the requested changes, check the new interval against other active reservations, and save atomically. Return the updated persisted record, or a structured conflict/validation error. The assistant must explain the proposed changes and get confirmation first. |
| `cancel_reservation(reservation_id, requester_name)` | Cancel an existing reservation after verifying requester name. | Mark the record cancelled and retain it for history. Return the persisted cancellation status. A cancelled reservation no longer blocks availability. The assistant must identify the booking and get confirmation first. |
| `list_equipment(filters)`                                                        | Search or filter the equipment inventory for the dashboard or to resolve a user's item request. Filters may include text/name, category, location, and active status.                          | Return a bounded, paginated list of equipment with the fields needed for display and booking, such as ID, name, category, location, and active status. This is read-only.                                                                                                                                                                                       |
| `list_reservations(filters)`                                                     | Read reservations for the dashboard. Filters may include equipment, status, requester where authorized, and a time range; support bounded pagination/sorting.                                  | Return persisted reservation rows suitable for the dashboard, including equipment, time range, status, and permitted requester details. This is read-only and must respect access rules.                                                                                                                                                                        |

MCP handlers validate required fields, parse and normalize timestamps, enforce authorization and business rules, and return structured success/error results. Dashboard reads use these read-only tools; reservation writes go through the booking service. Ask for user confirmation before create, modify, or cancel actions. Never treat generated text as evidence of a database write.

