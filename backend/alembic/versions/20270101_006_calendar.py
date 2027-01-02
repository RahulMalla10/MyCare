"""Add private calendar schedules and completion records."""

from alembic import op
import sqlalchemy as sa

revision = "20270101_006"
down_revision = "20261231_005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendar_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("recurrence", sa.String(length=16), nullable=False),
        sa.Column("repeat_days", sa.JSON(), nullable=False),
        sa.Column("recurrence_end_date", sa.Date(), nullable=True),
        sa.Column("patient_medicine_id", sa.Integer(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_medicine_id"], ["patient_medicines.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_calendar_events_patient_id", "calendar_events", ["patient_id"])

    op.create_table(
        "calendar_occurrences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("occurrence_date", sa.Date(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["calendar_events.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("event_id", "occurrence_date", name="uq_calendar_occurrences_event_date"),
    )
    op.create_index("ix_calendar_occurrences_event_id", "calendar_occurrences", ["event_id"])


def downgrade() -> None:
    op.drop_index("ix_calendar_occurrences_event_id", table_name="calendar_occurrences")
    op.drop_table("calendar_occurrences")
    op.drop_index("ix_calendar_events_patient_id", table_name="calendar_events")
    op.drop_table("calendar_events")
