"""Add search runs and price snapshots.

Revision ID: 82ab16c74f21
Revises: 4f21e223b750
"""

from alembic import op
import sqlalchemy as sa


revision = "82ab16c74f21"
down_revision = "4f21e223b750"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Старое ограничение допускает одинаковые артикулы в разных регистрах.
    # При наличии таких записей останавливаем миграцию, сохраняя их историю.
    duplicates = op.get_bind().execute(sa.text(
        "SELECT 1 FROM offers GROUP BY lower(marketplace), external_id "
        "HAVING count(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError("Найдены дубликаты артикулов с разным регистром площадки. Требуется отдельное объединение.")

    op.add_column("products", sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False))
    with op.batch_alter_table("offers") as batch:
        batch.drop_constraint("uq_marketplace_external_id", type_="unique")
        batch.add_column(sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch.add_column(sa.Column("title", sa.String(500), nullable=True))
        batch.add_column(sa.Column("brand", sa.String(150), nullable=True))
        batch.add_column(sa.Column("model", sa.String(200), nullable=True))
        batch.add_column(sa.Column("category", sa.String(150), nullable=True))
        batch.add_column(sa.Column("gtin", sa.String(14), nullable=True))
        batch.add_column(sa.Column("variant_attributes", sa.JSON(), nullable=True))
    op.create_index(
        "uq_offer_scope_marketplace_external_id", "offers",
        [sa.text("lower(marketplace)"), "external_id", "is_demo"], unique=True,
    )
    op.create_table(
        "search_runs",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "price_snapshots",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("run_id", sa.String(100), sa.ForeignKey("search_runs.id"), nullable=False),
        sa.Column("offer_id", sa.UUID(), sa.ForeignKey("offers.id"), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "offer_id", name="uq_price_snapshot_run_offer"),
        sa.CheckConstraint("price > 0 AND price < 10000000000", name="ck_price_snapshot_price"),
        sa.CheckConstraint("currency = 'RUB'", name="ck_price_snapshot_currency"),
    )


def downgrade() -> None:
    op.drop_table("price_snapshots")
    op.drop_table("search_runs")
    op.drop_index("uq_offer_scope_marketplace_external_id", table_name="offers")
    with op.batch_alter_table("offers") as batch:
        batch.create_unique_constraint("uq_marketplace_external_id", ["marketplace", "external_id"])
        for column in ("variant_attributes", "gtin", "category", "model", "brand", "title", "is_demo"):
            batch.drop_column(column)
    op.drop_column("products", "is_demo")
