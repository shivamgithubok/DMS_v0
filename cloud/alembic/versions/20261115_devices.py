"""Registered Jetsons. Unknown MQTT ids are not attached to ride-1842.

Revision ID: 20261115_devices
Revises: 20261114_clip_expiry
"""

from alembic import op

revision = "20261115_devices"
down_revision = "20261114_clip_expiry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS devices (
            id VARCHAR(128) PRIMARY KEY,
            ride_id VARCHAR(64),
            name VARCHAR(128) DEFAULT '',
            media_key_hash VARCHAR(64) DEFAULT '',
            status VARCHAR(16) DEFAULT 'active',
            last_seen_at BIGINT DEFAULT 0
        )
        """
    )
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_devices_ride_id ON devices (ride_id)")
    op.execute(
        """
        INSERT INTO devices (id, ride_id, name, status)
        SELECT device_id, id, 'Bench', 'active' FROM rides
        WHERE device_id IS NOT NULL AND device_id <> ''
        ON CONFLICT (id) DO NOTHING
        """
    )


def downgrade() -> None:
    pass
