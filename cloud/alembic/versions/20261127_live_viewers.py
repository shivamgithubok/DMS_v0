"""Guardians watching one trip. A new trip on the same cab does not keep them.

Revision ID: 20261127_live_viewers
Revises: 20261125_roles
"""

from alembic import op

revision = "20261127_live_viewers"
down_revision = "20261125_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS live_viewers (
            pk SERIAL PRIMARY KEY,
            ride_id VARCHAR(64),
            started_at BIGINT,
            person_id VARCHAR(64),
            joined_at BIGINT DEFAULT 0,
            CONSTRAINT live_viewer_trip_person UNIQUE (ride_id, started_at, person_id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_live_viewers_ride_id ON live_viewers (ride_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_live_viewers_started_at ON live_viewers (started_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_live_viewers_person_id ON live_viewers (person_id)")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP TABLE IF EXISTS live_viewers")
