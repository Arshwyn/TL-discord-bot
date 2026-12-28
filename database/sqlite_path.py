import os
from sqlalchemy.engine import make_url


def ensure_sqlite_directory(database_url: str) -> None:
    """Create the parent directory of a SQLite database file, which SQLite will not do itself."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    path = url.database  # excludes the query string
    if not path or path == ":memory:" or path.startswith("file:"):
        return
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
