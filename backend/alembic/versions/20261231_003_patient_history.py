"""Add patient-entered history, medicines, and lifestyle information."""

from alembic import op
import sqlalchemy as sa

revision = "20261231_003"
down_revision = "20261231_002"
branch_labels = None
depends_on = None


def _table_columns(table_name: str) -> set[str] | None:
    inspector = sa.inspect(op.get_bind())
    if table_name not in inspector.get_table_names():
        return None
    return {column["name"] for column in inspector.get_columns(table_name)}


def _require_columns(table_name: str, required: set[str]) -> None:
    columns = _table_columns(table_name)
    if columns is None:
        raise RuntimeError(f"Expected table {table_name} to exist.")
    missing = required - columns
    if missing:
        raise RuntimeError(f"Table {table_name} is missing required columns: {sorted(missing)}")


def _ensure_index(index_name: str, table_name: str, columns: list[str]) -> None:
    indexes = sa.inspect(op.get_bind()).get_indexes(table_name)
    if not any(index["name"] == index_name for index in indexes):
        op.create_index(index_name, table_name, columns)


def upgrade() -> None:
    profile_columns = _table_columns("patient_profiles")
    if profile_columns is None:
        raise RuntimeError("Expected table patient_profiles to exist.")
    if "emergency_contact" not in profile_columns:
        op.add_column("patient_profiles", sa.Column("emergency_contact", sa.String(length=255), nullable=True))
    if "version" not in profile_columns:
        op.add_column(
            "patient_profiles",
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        )

    if _table_columns("history_entries") is None:
        op.create_table(
            "history_entries",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("patient_id", sa.Integer(), nullable=False),
            sa.Column("kind", sa.String(length=40), nullable=False),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("end_date", sa.Date(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        )
    _require_columns(
        "history_entries",
        {
            "id",
            "patient_id",
            "kind",
            "title",
            "details",
            "start_date",
            "end_date",
            "deleted_at",
            "version",
            "created_at",
            "updated_at",
        },
    )
    _ensure_index("ix_history_entries_patient_id", "history_entries", ["patient_id"])

    if _table_columns("patient_medicines") is None:
        op.create_table(
            "patient_medicines",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("patient_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("strength", sa.String(length=120), nullable=True),
            sa.Column("frequency", sa.String(length=255), nullable=True),
            sa.Column("still_taking", sa.Boolean(), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        )
    _require_columns(
        "patient_medicines",
        {
            "id",
            "patient_id",
            "name",
            "strength",
            "frequency",
            "still_taking",
            "deleted_at",
            "version",
            "created_at",
            "updated_at",
        },
    )
    _ensure_index("ix_patient_medicines_patient_id", "patient_medicines", ["patient_id"])

    if _table_columns("habits") is None:
        op.create_table(
            "habits",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("patient_id", sa.Integer(), nullable=False),
            sa.Column("activity", sa.String(length=1000), nullable=True),
            sa.Column("tobacco", sa.String(length=1000), nullable=True),
            sa.Column("alcohol", sa.String(length=1000), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("patient_id", name="uq_habits_patient_id"),
        )
    _require_columns(
        "habits",
        {"id", "patient_id", "activity", "tobacco", "alcohol", "notes", "version", "updated_at"},
    )
    inspector = sa.inspect(op.get_bind())
    unique_patient_id = any(
        set(constraint["column_names"]) == {"patient_id"}
        for constraint in inspector.get_unique_constraints("habits")
    ) or any(
        index["unique"] and set(index["column_names"]) == {"patient_id"}
        for index in inspector.get_indexes("habits")
    )
    if not unique_patient_id:
        op.create_index("uq_habits_patient_id", "habits", ["patient_id"], unique=True)


def downgrade() -> None:
    op.drop_table("habits")
    op.drop_index("ix_patient_medicines_patient_id", table_name="patient_medicines")
    op.drop_table("patient_medicines")
    op.drop_index("ix_history_entries_patient_id", table_name="history_entries")
    op.drop_table("history_entries")
    op.drop_column("patient_profiles", "version")
    op.drop_column("patient_profiles", "emergency_contact")
