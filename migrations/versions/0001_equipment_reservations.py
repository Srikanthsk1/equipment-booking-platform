"""Create equipment and reservation tables with overlap protection."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ExcludeConstraint

revision = "0001_equipment_reservations"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create equipment and reservation tables and their constraints."""
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "equipment",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False, unique=True),
        sa.Column("category", sa.String(100)),
        sa.Column("description", sa.Text()),
        sa.Column("location", sa.String(200)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_table(
        "reservations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("equipment_id", sa.Uuid(), sa.ForeignKey(
            "equipment.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requester_name", sa.String(160), nullable=False),
        sa.Column("requester_contact", sa.String(320)),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="confirmed"),
        sa.Column("purpose", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("start_at < end_at", name="ck_reservation_valid_interval"),
        sa.CheckConstraint("status IN ('confirmed', 'cancelled')", name="ck_reservation_status"),
        ExcludeConstraint(
            ("equipment_id", "="),
            (sa.text("tstzrange(start_at, end_at, '[)')"), "&&"),
            where=sa.text("status = 'confirmed'"),
            name="ex_reservation_no_overlap",
            using="gist",
        ),
    )
    op.create_index("ix_reservations_equipment_status", "reservations", ["equipment_id", "status"])
    op.create_index("ix_reservations_time", "reservations", ["start_at", "end_at"])


def downgrade() -> None:
    """Drop reservation and equipment tables."""
    op.drop_index("ix_reservations_time", table_name="reservations")
    op.drop_index("ix_reservations_equipment_status", table_name="reservations")
    op.drop_table("reservations")
    op.drop_table("equipment")

