"""Associate each refresh family with a device session."""

import sqlalchemy as sa
from alembic import op

revision = "0004_auth_sessions"
down_revision = "0003_tenant_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    instant = sa.DateTime(timezone=True)
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("user_agent", sa.String(512)),
        sa.Column("created_at", instant, nullable=False, server_default=sa.func.now()),
        sa.Column("last_used_at", instant, nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", instant, nullable=False),
        sa.Column("revoked_at", instant),
        sa.UniqueConstraint("id", "user_id", name="uq_sessions_id_user"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.add_column("refresh_tokens", sa.Column("used_at", instant))
    # 0003 scoped family IDs by user. Preserve every token and replacement link
    # even if two different users happen to share a legacy family UUID.
    op.execute("""WITH families AS (
        SELECT user_id, family_id,
               row_number() OVER (PARTITION BY family_id ORDER BY user_id) AS position
        FROM refresh_tokens GROUP BY user_id, family_id
    ), remapped AS MATERIALIZED (
        SELECT user_id, family_id, gen_random_uuid() AS new_id FROM families WHERE position > 1
    )
    UPDATE refresh_tokens t SET family_id = r.new_id FROM remapped r
    WHERE t.user_id = r.user_id AND t.family_id = r.family_id""")
    op.execute("""INSERT INTO sessions (id, user_id, created_at, last_used_at, expires_at, revoked_at)
        SELECT family_id, user_id, min(created_at), max(created_at),
               coalesce(max(expires_at) FILTER (WHERE revoked_at IS NULL), max(expires_at)),
               CASE WHEN bool_and(revoked_at IS NOT NULL) THEN max(revoked_at) END
        FROM refresh_tokens GROUP BY family_id, user_id""")
    op.execute("""UPDATE refresh_tokens old SET used_at = replacement.created_at
        FROM refresh_tokens replacement WHERE old.replaced_by_id = replacement.id""")
    op.create_foreign_key(
        "fk_refresh_session_owner",
        "refresh_tokens",
        "sessions",
        ["family_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )


def downgrade():
    op.drop_constraint("fk_refresh_session_owner", "refresh_tokens", type_="foreignkey")
    op.drop_column("refresh_tokens", "used_at")
    op.drop_table("sessions")
