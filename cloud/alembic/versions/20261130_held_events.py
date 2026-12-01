"""Hold trip alerts, scene text, and route points until a passenger claims the trip.

Revision ID: 20261130_held_events
Revises: 20261127_live_viewers
"""

from alembic import op

revision = "20261130_held_events"
down_revision = "20261127_live_viewers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS held_events (
            pk SERIAL PRIMARY KEY,
            ride_id VARCHAR(64),
            started_at BIGINT,
            kind VARCHAR(16) DEFAULT '',
            body TEXT DEFAULT ''
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_held_events_ride_id ON held_events (ride_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_held_events_started_at ON held_events (started_at)")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP TABLE IF EXISTS held_events")
