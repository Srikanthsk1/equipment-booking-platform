"""Remove thread activity metadata previously used for automatic retention."""

from alembic import op

revision = "0004_remove_thread_activity"
down_revision = "0003_pending_confirmation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Drop the unused last-active index and column."""
    op.drop_index("ix_conversation_threads_last_active", table_name="conversation_threads")
    op.drop_column("conversation_threads", "last_active_at")


def downgrade() -> None:
    """Restore the last-active column and index."""
    import sqlalchemy as sa

    op.add_column(
        "conversation_threads",
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_conversation_threads_last_active",
        "conversation_threads",
        ["last_active_at"],
    )
