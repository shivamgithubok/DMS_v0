"""Watchers: Priya watches Meera. passenger_id on a ride names who is in the cab.

Revision ID: 20261118_watchers
Revises: 20261116_people
"""

from alembic import op

revision = "20261118_watchers"
down_revision = "20261116_people"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE rides ADD COLUMN IF NOT EXISTS passenger_id VARCHAR(64) DEFAULT ''")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS watchers (
            pk SERIAL PRIMARY KEY,
            id VARCHAR(64) UNIQUE,
            watcher_id VARCHAR(64),
            subject_id VARCHAR(64),
            status VARCHAR(16) DEFAULT 'pending',
            can_notify BOOLEAN DEFAULT TRUE,
            can_watch BOOLEAN DEFAULT FALSE,
            can_talk BOOLEAN DEFAULT FALSE
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_watchers_watcher_id ON watchers (watcher_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_watchers_subject_id ON watchers (subject_id)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS watcher_subject ON watchers (watcher_id, subject_id)")


def downgrade() -> None:
    pass
