"""Driver enrollments: Jetson roster key to person. No embeddings.

Revision ID: 20261118_drivers
Revises: 20261118_occupants
"""

from alembic import op

revision = "20261118_drivers"
down_revision = "20261118_occupants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE trips ADD COLUMN IF NOT EXISTS driver_roster_key VARCHAR(64) DEFAULT ''")
    op.execute("ALTER TABLE trips ADD COLUMN IF NOT EXISTS driver_known BOOLEAN DEFAULT FALSE")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS driver_enrollments (
            pk SERIAL PRIMARY KEY,
            device_id VARCHAR(128),
            roster_key VARCHAR(64),
            person_id VARCHAR(64)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_driver_enrollments_device_id ON driver_enrollments (device_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_driver_enrollments_person_id ON driver_enrollments (person_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS driver_enroll_device_roster ON driver_enrollments (device_id, roster_key)"
    )


def downgrade() -> None:
    pass
