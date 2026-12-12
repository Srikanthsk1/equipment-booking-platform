"""Track LangGraph thread activity for privacy retention cleanup."""

from alembic import op
import sqlalchemy as sa

revision = "0002_conversation_threads"
down_revision = "0001_equipment_reservations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the conversation thread metadata table."""
    op.create_table(
        "conversation_threads",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index(
        "ix_conversation_threads_last_active", "conversation_threads", ["last_active_at"]
    )


def downgrade() -> None:
    """Drop the conversation thread metadata table."""
    op.drop_index("ix_conversation_threads_last_active", table_name="conversation_threads")
    op.drop_table("conversation_threads")

