"""Add partial index for catalog media listing."""

import sqlalchemy as sa

from alembic import op

revision = "0009_media_catalog_index"
down_revision = "0008_request_statuses"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "idx_media_catalog_created_at",
        "media",
        [sa.text("created_at DESC"), sa.text("id DESC")],
        postgresql_where=sa.text("object_key LIKE 'catalog/%'"),
    )


def downgrade():
    op.drop_index("idx_media_catalog_created_at", table_name="media")
