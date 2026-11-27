"""reviews table and users.new_cards_per_day

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-27
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("new_cards_per_day", sa.Integer(), nullable=False, server_default="20")
        )

    def fk(col, target):
        return sa.ForeignKeyConstraint(
            [col], [f"{target}.id"], name=f"fk_reviews_{col}_{target}", ondelete="CASCADE"
        )

    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("response_ms", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("easiness_before", sa.Float(), nullable=False),
        sa.Column("easiness_after", sa.Float(), nullable=False),
        sa.Column("repetitions_before", sa.Integer(), nullable=False),
        sa.Column("repetitions_after", sa.Integer(), nullable=False),
        sa.Column("interval_before", sa.Integer(), nullable=False),
        sa.Column("interval_after", sa.Integer(), nullable=False),
        sa.Column("due_before", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_after", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_reviews"),
        fk("user_id", "users"),
        fk("card_id", "cards"),
    )
    op.create_index("ix_reviews_user_id", "reviews", ["user_id"])
    op.create_index("ix_reviews_card_id", "reviews", ["card_id"])
    op.create_index("ix_reviews_user_id_reviewed_at", "reviews", ["user_id", "reviewed_at"])


def downgrade() -> None:
    op.drop_table("reviews")
    # Native DROP COLUMN: a batch rebuild would DROP the users table, and with the
    # FK pragma on that cascades into every table that references users.
    op.execute("ALTER TABLE users DROP COLUMN new_cards_per_day")
