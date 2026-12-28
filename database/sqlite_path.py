import os
from sqlalchemy.engine import make_url

DEFAULT_DATABASE_URL = "sqlite:///./data/guild_bot.db"


def _sqlite_file_path(database_url: str) -> str | None:
    """Return the file a SQLite URL points at, or None when there is no plain file path."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return None
    path = url.database  # excludes the query string
    if not path or path == ":memory:" or path.startswith("file:"):
        return None
    return path


def ensure_sqlite_directory(database_url: str) -> None:
    """Create the parent directory of a SQLite database file, which SQLite will not do itself."""
    path = _sqlite_file_path(database_url)
    if path and os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)


def sqlite_write_problem(database_url: str) -> str | None:
    """Explain why a SQLite database cannot be written, or return None if nothing stands in the way."""
    path = _sqlite_file_path(database_url)
    if path is None:
        return None
    if os.path.isdir(path):
        return (
            f"Cannot write the SQLite database {path}: that path is a directory, not a file. "
            "Remove the directory or set DATABASE_URL to a file path."
        )
    directory = os.path.dirname(path) or "."
    try:
        ensure_sqlite_directory(database_url)
        # SQLite creates its journal next to the database, so the directory must be writable too.
        writable = os.access(directory, os.W_OK | os.X_OK) and (
            not os.path.exists(path) or os.access(path, os.R_OK | os.W_OK)
        )
    except OSError:
        writable = False
    if writable:
        return None
    user = f"UID {os.getuid()}" if hasattr(os, "getuid") else "the current user"
    return (
        f"Cannot write the SQLite database {path}: the bot runs as {user}. Make the directory "
        f"{directory} writable and the database file readable and writable by that user (in Docker: run "
        "'sudo chown -R 10001:10001 ./data' on the host)."
    )
