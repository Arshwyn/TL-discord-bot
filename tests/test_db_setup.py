import importlib
import os
import sys
import tempfile
import unittest
from unittest import mock


class EngineArgumentTests(unittest.TestCase):
    def engine_call(self, url):
        """Import database.db_setup afresh for one URL and return the create_engine call."""
        saved = sys.modules.pop("database.db_setup", None)
        try:
            with mock.patch.dict(os.environ, {"DATABASE_URL": url}), \
                    mock.patch("sqlalchemy.create_engine") as create_engine:
                importlib.import_module("database.db_setup")
        finally:
            sys.modules.pop("database.db_setup", None)
            if saved is not None:
                sys.modules["database.db_setup"] = saved
        return create_engine.call_args

    def test_sqlite_allows_use_across_threads(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{tmp}/bot.db"
            self.assertEqual(
                self.engine_call(url), mock.call(url, connect_args={"check_same_thread": False})
            )

    def test_other_backends_get_no_sqlite_arguments(self):
        url = "postgresql://user@db.example.com/bot"
        self.assertEqual(self.engine_call(url), mock.call(url, connect_args={}))
