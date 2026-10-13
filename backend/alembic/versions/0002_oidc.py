"""External identities and explicit local-password eligibility."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("password_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table("external_identities",
        sa.Column("issuer", sa.String(512), primary_key=True),
        sa.Column("subject", sa.String(255), primary_key=True),
        sa.Column("user_id", sa.String(36), nullable=False))
    op.create_index("ix_external_identities_user_id", "external_identities", ["user_id"])


def downgrade():
    op.drop_table("external_identities")
    op.drop_column("users", "password_enabled")
