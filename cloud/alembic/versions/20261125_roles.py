"""Role-based phone accounts: people.role and guardian_links keyed by phone.

Demo people and the old watchers rows are cleaned up by ``db.migrate_roles`` at startup.

Revision ID: 20261125_roles
Revises: 20261118_drivers
"""

from alembic import op

revision = "20261125_roles"
down_revision = "20261118_drivers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE people ADD COLUMN IF NOT EXISTS role VARCHAR(16) DEFAULT ''")
    op.execute("CREATE INDEX IF NOT EXISTS ix_people_phone ON people (phone)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS guardian_links (
            pk SERIAL PRIMARY KEY,
            id VARCHAR(64) UNIQUE,
            passenger_id VARCHAR(64),
            guardian_phone VARCHAR(32),
            guardian_id VARCHAR(64) DEFAULT '',
            name VARCHAR(128) DEFAULT '',
            relationship VARCHAR(64) DEFAULT '',
            status VARCHAR(16) DEFAULT 'pending',
            can_notify BOOLEAN DEFAULT TRUE,
            can_watch BOOLEAN DEFAULT TRUE,
            can_talk BOOLEAN DEFAULT TRUE,
            created_at BIGINT DEFAULT 0,
            linked_at BIGINT
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_guardian_links_passenger_id ON guardian_links (passenger_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_guardian_links_guardian_phone ON guardian_links (guardian_phone)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_guardian_links_guardian_id ON guardian_links (guardian_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS guardian_link_phone ON guardian_links (passenger_id, guardian_phone)"
    )


def downgrade() -> None:
    pass
