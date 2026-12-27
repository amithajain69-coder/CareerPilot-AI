"""Add analysis failure details and daily-quota index.

Revision ID: 0003_analysis_jobs
Revises: 0002_auth_refresh_tokens
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_analysis_jobs"
down_revision: str | None = "0002_auth_refresh_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("analyses", sa.Column("error_message", sa.Text(), nullable=True))
    op.create_index(
        "ix_analyses_created_resume",
        "analyses",
        ["created_at", "resume_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_analyses_created_resume", table_name="analyses")
    op.drop_column("analyses", "error_message")
