"""Persist background search jobs."""
from alembic import op
import sqlalchemy as sa

revision = "b33c19eaf547"
down_revision = "82ab16c74f21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "search_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("cache_key", sa.String(64), nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("collection_options", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.CheckConstraint("status IN ('queued', 'running', 'partial', 'done', 'failed')",
                           name="ck_search_job_status"),
    )
    op.create_index("ix_search_jobs_cache", "search_jobs", ["owner_id", "cache_key", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_search_jobs_cache", table_name="search_jobs")
    op.drop_table("search_jobs")
