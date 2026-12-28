"""Guards that let every Alembic revision run against whatever schema already exists.

Offline (`--sql`) mode has no database to inspect, so there every step is emitted: tables are
reported absent so that they get created, and columns present so that they get used or dropped.
"""
import sqlalchemy as sa
from alembic import context, op


def has_table(table: str) -> bool:
    if context.is_offline_mode():
        return False
    return sa.inspect(op.get_bind()).has_table(table)


def has_column(table: str, column: str) -> bool:
    if context.is_offline_mode():
        return True
    return any(c["name"] == column for c in sa.inspect(op.get_bind()).get_columns(table))


def add_column_if_missing(table: str, column: sa.Column) -> None:
    if context.is_offline_mode() or not has_column(table, column.name):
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
