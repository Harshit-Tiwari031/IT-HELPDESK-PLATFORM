"""Store requester feedback on admin-resolved tickets."""

from alembic import op
import sqlalchemy as sa


revision = "0006_ticket_feedback"
down_revision = "0005_ticket_resolution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("feedback_rating", sa.Integer(), nullable=True))
    op.add_column("tickets", sa.Column("feedback_comment", sa.Text(), nullable=True))
    op.add_column("tickets", sa.Column("feedback_submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_tickets_feedback_rating_range",
        "tickets",
        "feedback_rating IS NULL OR (feedback_rating >= 1 AND feedback_rating <= 5)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_tickets_feedback_rating_range", "tickets", type_="check")
    op.drop_column("tickets", "feedback_submitted_at")
    op.drop_column("tickets", "feedback_comment")
    op.drop_column("tickets", "feedback_rating")
