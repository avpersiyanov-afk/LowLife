from alembic import op
from apps.engineering.schema_v1 import meta, LEGEND_TABLES

revision = "004"
down_revision = "003"


def upgrade():
    meta.create_all(op.get_bind(), tables=LEGEND_TABLES, checkfirst=False)


def downgrade():
    raise RuntimeError("Restore a pre-upgrade backup")
