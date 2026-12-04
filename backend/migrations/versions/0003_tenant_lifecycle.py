"""Track tenant lifecycle, invitation acceptance and absolute session expiry."""

import sqlalchemy as sa
from alembic import op

revision = "0003_tenant_lifecycle"
down_revision = "0002_tenant_models"
branch_labels = None
depends_on = None

tracked = {
    "users": "created_at",
    "organizations": "created_at",
    "workspaces": "created_at",
    "organization_members": "joined_at",
    "workspace_members": "joined_at",
}
instant = sa.DateTime(timezone=True)


def upgrade() -> None:
    # Build the unique index first. PostgreSQL aborts the transaction if historical
    # identities collide, so an operator can reconcile them without losing accounts.
    op.create_index(
        "uq_users_email_normalized", "users", [sa.text("lower(btrim(email))")], unique=True
    )
    op.drop_index("ix_users_email", table_name="users")
    op.add_column(
        "users", sa.Column("created_at", instant, nullable=False, server_default=sa.func.now())
    )
    op.execute("""
        CREATE FUNCTION dataforge_touch_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN NEW.updated_at := clock_timestamp(); RETURN NEW; END $$""")
    for table, original in tracked.items():
        op.add_column(table, sa.Column("updated_at", instant))
        op.execute(f"UPDATE {table} SET updated_at = {original}")
        op.alter_column(table, "updated_at", nullable=False, server_default=sa.func.now())
        op.execute(f"""CREATE TRIGGER touch_updated_at BEFORE UPDATE ON {table}
            FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
            EXECUTE FUNCTION dataforge_touch_updated_at()""")

    op.add_column("invitations", sa.Column("accepted_at", instant))
    op.add_column(
        "invitations",
        sa.Column(
            "accepted_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", name="fk_invitation_acceptor", ondelete="RESTRICT"),
        ),
    )
    op.execute(
        "UPDATE invitations SET email = lower(btrim(email)) WHERE email <> lower(btrim(email))"
    )
    op.execute("""CREATE FUNCTION dataforge_normalize_invitee() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN NEW.email := lower(btrim(NEW.email)); RETURN NEW; END $$""")
    op.execute("""CREATE TRIGGER normalize_invitee BEFORE INSERT OR UPDATE OF email ON invitations
        FOR EACH ROW EXECUTE FUNCTION dataforge_normalize_invitee()""")
    # Existing accepted records have no trustworthy acceptance history.
    op.create_check_constraint(
        "ck_invitation_acceptance",
        "invitations",
        "(status = 'accepted' AND accepted_at IS NOT NULL AND accepted_by IS NOT NULL) OR "
        "(status <> 'accepted' AND accepted_at IS NULL AND accepted_by IS NULL)",
        postgresql_not_valid=True,
    )

    op.execute("""DO $$ BEGIN
        IF NOT EXISTS (SELECT 1 FROM invitations WHERE status = 'accepted') THEN
            ALTER TABLE invitations VALIDATE CONSTRAINT ck_invitation_acceptance;
        END IF;
    END $$""")

    op.add_column("refresh_tokens", sa.Column("family_expires_at", instant))
    op.execute("""UPDATE refresh_tokens t SET family_expires_at = f.deadline
        FROM (SELECT user_id, family_id, max(expires_at) AS deadline FROM refresh_tokens
              GROUP BY user_id, family_id) f
        WHERE t.user_id = f.user_id AND t.family_id = f.family_id""")
    op.alter_column("refresh_tokens", "family_expires_at", nullable=False)
    op.create_check_constraint(
        "ck_refresh_family_expiry", "refresh_tokens", "expires_at <= family_expires_at"
    )


def downgrade() -> None:
    op.drop_constraint("ck_refresh_family_expiry", "refresh_tokens")
    op.drop_column("refresh_tokens", "family_expires_at")
    op.drop_constraint("ck_invitation_acceptance", "invitations")
    op.execute("DROP TRIGGER normalize_invitee ON invitations")
    op.execute("DROP FUNCTION dataforge_normalize_invitee()")
    op.drop_column("invitations", "accepted_by")
    op.drop_column("invitations", "accepted_at")
    for table in tracked:
        op.execute(f"DROP TRIGGER touch_updated_at ON {table}")
        op.drop_column(table, "updated_at")
    op.execute("DROP FUNCTION dataforge_touch_updated_at()")
    op.drop_column("users", "created_at")
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.drop_index("uq_users_email_normalized", table_name="users")
