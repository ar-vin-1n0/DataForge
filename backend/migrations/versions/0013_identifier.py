"""Keep the selected identifier with its dataset column."""

import sqlalchemy as sa
from alembic import op

revision = "0013_identifier"
down_revision = "0012_library"


def upgrade():
    op.add_column(
        "dataset_columns",
        sa.Column("is_identifier", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("dataset_columns", "is_identifier")
