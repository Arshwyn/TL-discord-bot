"""Guards that let every Alembic revision run against whatever schema already exists."""
import sqlalchemy as sa
from alembic import op


def has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def has_column(table: str, column: str) -> bool:
    return any(c["name"] == column for c in sa.inspect(op.get_bind()).get_columns(table))


def add_column_if_missing(table: str, column: sa.Column) -> None:
    if not has_column(table, column.name):
        op.add_column(table, column)


def drop_column_if_present(table: str, column: str) -> None:
    """Drop a column by rebuilding the table, which SQLite needs for some columns."""
    # An interrupted rebuild can leave the temporary copy behind; the original is still intact.
    leftover = f"_alembic_tmp_{table}"
    if has_table(table) and has_table(leftover):
        op.drop_table(leftover)
    if has_column(table, column):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column(column)
