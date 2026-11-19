"""People and ride members. Guardian rows stay as a phone-compatible mirror.

Revision ID: 20261116_people
Revises: 20261115_devices
"""

from alembic import op

revision = "20261116_people"
down_revision = "20261115_devices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS people (
            id VARCHAR(64) PRIMARY KEY,
            name VARCHAR(128) DEFAULT '',
            phone VARCHAR(64) DEFAULT '',
            push_token VARCHAR(512) DEFAULT ''
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ride_members (
            pk SERIAL PRIMARY KEY,
            ride_id VARCHAR(64),
            person_id VARCHAR(64),
            role VARCHAR(32) DEFAULT 'guardian',
            relationship VARCHAR(64) DEFAULT '',
            sharing BOOLEAN DEFAULT TRUE,
            can_notify BOOLEAN DEFAULT TRUE,
            can_watch BOOLEAN DEFAULT FALSE,
            can_talk BOOLEAN DEFAULT FALSE,
            last_notified_at BIGINT
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_ride_members_ride_id ON ride_members (ride_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ride_members_person_id ON ride_members (person_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ride_member_person ON ride_members (ride_id, person_id)"
    )
    op.execute(
        """
        INSERT INTO people (id, name, phone, push_token)
        SELECT id, name, phone, COALESCE(push_token, '') FROM guardians
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO ride_members (ride_id, person_id, role, relationship, sharing, can_notify, can_watch, can_talk, last_notified_at)
        SELECT ride_id, id, 'guardian', relationship, sharing, can_notify, can_watch, can_talk, last_notified_at
        FROM guardians
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    pass
