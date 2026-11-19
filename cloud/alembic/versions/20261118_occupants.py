"""Trip occupants and a short claim code for “I’m in this cab.”

Revision ID: 20261118_occupants
Revises: 20261118_watchers
"""

from alembic import op

revision = "20261118_occupants"
down_revision = "20261118_watchers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE trips ADD COLUMN IF NOT EXISTS claim_code VARCHAR(16)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS trips_claim_code ON trips (claim_code) WHERE claim_code IS NOT NULL"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS trip_occupants (
            pk SERIAL PRIMARY KEY,
            ride_id VARCHAR(64),
            started_at BIGINT,
            person_id VARCHAR(64),
            role VARCHAR(32) DEFAULT 'passenger'
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_trip_occupants_ride_id ON trip_occupants (ride_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_trip_occupants_person_id ON trip_occupants (person_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS trip_occupant_person ON trip_occupants (ride_id, started_at, person_id)"
    )


def downgrade() -> None:
    pass
