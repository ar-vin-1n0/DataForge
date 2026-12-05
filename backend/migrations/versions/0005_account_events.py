"""Record account verification, password changes and successful logins."""

import sqlalchemy as sa
from alembic import op

revision = "0005_account_events"
down_revision = "0004_auth_sessions"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("email_verified_at", "password_changed_at", "last_login_at"):
        op.add_column("users", sa.Column(name, sa.DateTime(timezone=True), nullable=True))


def downgrade():
    for name in ("last_login_at", "password_changed_at", "email_verified_at"):
        op.drop_column("users", name)
