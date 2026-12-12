"""Persist pending human approval state across UI reloads."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_pending_confirmation"
down_revision = "0002_conversation_threads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add persisted pending confirmation state to conversation threads."""
    op.add_column("conversation_threads", sa.Column("pending_confirmation", JSONB()))


def downgrade() -> None:
    """Remove persisted pending confirmation state."""
    op.drop_column("conversation_threads", "pending_confirmation")

