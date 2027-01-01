"""Add full birth date and doctor visit records."""

from alembic import op
import sqlalchemy as sa

revision = "20261231_004"
down_revision = "20261231_003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    profile_columns = {column["name"] for column in inspector.get_columns("patient_profiles")}
    if "date_of_birth" not in profile_columns:
        op.add_column("patient_profiles", sa.Column("date_of_birth", sa.Date(), nullable=True))

    inspector = sa.inspect(op.get_bind())
    if "doctor_visits" not in inspector.get_table_names():
        op.create_table(
            "doctor_visits",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("patient_id", sa.Integer(), nullable=False),
            sa.Column("institution_name", sa.String(length=200), nullable=False),
            sa.Column("doctor_name", sa.String(length=160), nullable=False),
            sa.Column("visit_date", sa.Date(), nullable=False),
            sa.Column("follow_up_needed", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("follow_up_date", sa.Date(), nullable=True),
            sa.Column("follow_up_notes", sa.Text(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        )

    required = {
        "id",
        "patient_id",
        "institution_name",
        "doctor_name",
        "visit_date",
        "follow_up_needed",
        "follow_up_date",
        "follow_up_notes",
        "deleted_at",
        "version",
        "created_at",
        "updated_at",
    }
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("doctor_visits")}
    missing = required - columns
    if missing:
        raise RuntimeError(f"Table doctor_visits is missing required columns: {sorted(missing)}")

    indexes = sa.inspect(op.get_bind()).get_indexes("doctor_visits")
    if not any(index["name"] == "ix_doctor_visits_patient_id" for index in indexes):
        op.create_index("ix_doctor_visits_patient_id", "doctor_visits", ["patient_id"])


def downgrade() -> None:
    op.drop_index("ix_doctor_visits_patient_id", table_name="doctor_visits")
    op.drop_table("doctor_visits")
    op.drop_column("patient_profiles", "date_of_birth")
