"""Indexes for the published catalog and history."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.create_index("ix_release_digest", "releases", ["digest"])
    op.create_index(
        "ix_mapping_lookup",
        "equipment_schematic_mappings",
        ["system", "model_type", "priority"],
    )
    op.create_index("ix_binding_uid", "model_family_bindings", ["unique_id"])


def downgrade():
    op.drop_index("ix_release_digest", table_name="releases")
    op.drop_index("ix_mapping_lookup", table_name="equipment_schematic_mappings")
    op.drop_index("ix_binding_uid", table_name="model_family_bindings")
