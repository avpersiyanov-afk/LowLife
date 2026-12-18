from alembic import op
from apps.engineering.schema_v1 import meta, BASE_TABLES

revision = "001"
down_revision = None


def upgrade():
    meta.create_all(op.get_bind(), tables=BASE_TABLES, checkfirst=False)


def downgrade():
    raise RuntimeError("Restore a pre-upgrade backup")
