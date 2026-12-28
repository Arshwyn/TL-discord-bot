# database/db_setup.py
import os
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, Session
from database.models import Base
from database.sqlite_path import DEFAULT_DATABASE_URL, ensure_sqlite_directory

# Optional override via the DATABASE_URL environment variable.
DATABASE_URL = os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
ensure_sqlite_directory(DATABASE_URL)

connect_args = {}
if make_url(DATABASE_URL).get_backend_name() == "sqlite":
    # Required for multi-threaded SQLite usage in async apps; other drivers reject it
    connect_args["check_same_thread"] = False

engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """Create all tables if they do not exist."""
    Base.metadata.create_all(bind=engine)

def get_db() -> Generator[Session, None, None]:
    """Context manager generation for scoping db sessions inside cog executions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()