"""unique chunk index

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-27
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Chunks are rebuildable; the FTS delete trigger keeps the index in step.
    op.execute(
        "DELETE FROM chunks WHERE id NOT IN"
        " (SELECT MIN(id) FROM chunks GROUP BY lecture_id, slide_number, position)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_chunks_lecture_slide_position"
        " ON chunks (lecture_id, slide_number, position)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_chunks_lecture_slide_position")
