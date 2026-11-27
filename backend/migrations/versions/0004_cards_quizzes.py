"""cards and quizzes: decks, cards, quizzes, summaries, ai usage cost_estimated

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-27
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_usage") as batch:
        batch.add_column(
            sa.Column("cost_estimated", sa.Boolean(), nullable=False, server_default="0")
        )

    _ts = {"nullable": False, "server_default": sa.func.current_timestamp()}

    def fk(col, target, table, ondelete="CASCADE"):
        return sa.ForeignKeyConstraint(
            [col], [f"{target}.id"], name=f"fk_{table}_{col}_{target}", ondelete=ondelete
        )

    op.create_table(
        "decks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("name_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), **_ts),
        sa.PrimaryKeyConstraint("id", name="pk_decks"),
        fk("user_id", "users", "decks"),
        fk("subject_id", "subjects", "decks"),
        sa.UniqueConstraint(
            "user_id", "subject_id", "name_key", name="uq_decks_user_id_subject_id_name_key"
        ),
    )
    op.create_index("ix_decks_user_id", "decks", ["user_id"])
    op.create_index("ix_decks_subject_id", "decks", ["subject_id"])

    op.create_table(
        "cards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("deck_id", sa.Integer(), nullable=False),
        sa.Column("lecture_id", sa.Integer(), nullable=True),
        sa.Column("source_slides", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("type", sa.String(8), nullable=False),
        sa.Column("front", sa.Text(), nullable=False),
        sa.Column("back", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("origin", sa.String(4), nullable=False),
        sa.Column("support", sa.String(10), nullable=False),
        sa.Column("easiness", sa.Float(), nullable=False, server_default="2.5"),
        sa.Column("repetitions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("interval_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), **_ts),
        sa.Column("updated_at", sa.DateTime(timezone=True), **_ts),
        sa.PrimaryKeyConstraint("id", name="pk_cards"),
        fk("user_id", "users", "cards"),
        fk("deck_id", "decks", "cards"),
        fk("lecture_id", "lectures", "cards", ondelete="SET NULL"),
    )
    op.create_index("ix_cards_user_id", "cards", ["user_id"])
    op.create_index("ix_cards_deck_id", "cards", ["deck_id"])
    op.create_index("ix_cards_lecture_id", "cards", ["lecture_id"])

    op.create_table(
        "quizzes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lecture_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), **_ts),
        sa.PrimaryKeyConstraint("id", name="pk_quizzes"),
        fk("user_id", "users", "quizzes"),
        fk("lecture_id", "lectures", "quizzes"),
    )
    op.create_index("ix_quizzes_user_id", "quizzes", ["user_id"])
    op.create_index("ix_quizzes_lecture_id", "quizzes", ["lecture_id"])

    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("quiz_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("stem", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("correct_index", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(10), nullable=False),
        sa.Column("source_slides", sa.JSON(), nullable=False, server_default="[]"),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_questions"),
        fk("quiz_id", "quizzes", "quiz_questions"),
    )
    op.create_index("ix_quiz_questions_quiz_id", "quiz_questions", ["quiz_id"])

    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("chosen_index", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), **_ts),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_attempts"),
        fk("user_id", "users", "quiz_attempts"),
        fk("question_id", "quiz_questions", "quiz_attempts"),
    )
    op.create_index("ix_quiz_attempts_user_id", "quiz_attempts", ["user_id"])
    op.create_index("ix_quiz_attempts_question_id", "quiz_attempts", ["question_id"])

    op.create_table(
        "lecture_summaries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lecture_id", sa.Integer(), nullable=False),
        sa.Column("sections", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), **_ts),
        sa.PrimaryKeyConstraint("id", name="pk_lecture_summaries"),
        fk("user_id", "users", "lecture_summaries"),
        fk("lecture_id", "lectures", "lecture_summaries"),
        sa.UniqueConstraint("lecture_id", name="uq_lecture_summaries_lecture_id"),
    )
    op.create_index("ix_lecture_summaries_user_id", "lecture_summaries", ["user_id"])


def downgrade() -> None:
    for table in (
        "lecture_summaries",
        "quiz_attempts",
        "quiz_questions",
        "quizzes",
        "cards",
        "decks",
    ):
        op.drop_table(table)
    with op.batch_alter_table("ai_usage") as batch:
        batch.drop_column("cost_estimated")
