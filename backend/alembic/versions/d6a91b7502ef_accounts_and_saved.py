"""Accounts, reversible removal and saved comparisons."""
from alembic import op
import sqlalchemy as sa

revision = "d6a91b7502ef"
down_revision = "b33c19eaf547"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("ban_reason", sa.String(300)))
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("products", sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table("saved_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("offer_id", sa.Uuid(), sa.ForeignKey("offers.id", ondelete="CASCADE")),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("marketplace", sa.String(30), nullable=False),
        sa.Column("initial_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("target_price", sa.Numeric(12, 2)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("owner_id", "offer_id", name="uq_saved_owner_offer"))
    op.create_table("admin_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("subject", sa.String(600), nullable=False),
        sa.Column("reason", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))


def downgrade():
    op.drop_table("admin_logs")
    op.drop_table("saved_items")
    op.drop_column("products", "archived")
    for field in ("token_version", "ban_reason", "is_admin"):
        op.drop_column("users", field)
