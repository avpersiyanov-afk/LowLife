"""Enforce single revision and support lookup by run and rule."""

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.create_index(
        "uq_check_revision", "check_versions", ["rule", "revision"], unique=True
    )
    op.create_index("ix_check_pair", "check_results", ["run", "edition"])


def downgrade():
    op.drop_index("ix_check_pair", table_name="check_results")
    op.drop_index("uq_check_revision", table_name="check_versions")
