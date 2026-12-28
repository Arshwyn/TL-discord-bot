import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from discord.ext import commands

from database.sqlite_path import sqlite_write_problem

ROOT = Path(__file__).resolve().parent.parent


class TemporaryDirectoryTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def make_read_only(self, path):
        mode = path.stat().st_mode
        path.chmod(mode & ~0o222)
        self.addCleanup(path.chmod, mode)


@unittest.skipIf(getattr(os, "geteuid", lambda: -1)() == 0, "root ignores file permissions")
class UnwritableDatabaseTests(TemporaryDirectoryTestCase):
    def assert_reported(self, path):
        problem = sqlite_write_problem(f"sqlite:///{path}")
        self.assertIsNotNone(problem)
        for part in (str(path), f"UID {os.getuid()}", "writable", "10001"):
            self.assertIn(part, problem)
        self.assertNotIn("\n", problem)

    def test_read_only_directory_without_a_database(self):
        self.make_read_only(self.root)
        self.assert_reported(self.root / "bot.db")

    def test_writable_file_in_a_read_only_directory(self):
        (self.root / "bot.db").touch()
        self.make_read_only(self.root)
        self.assert_reported(self.root / "bot.db")

    def test_read_only_file_in_a_writable_directory(self):
        (self.root / "bot.db").touch()
        self.make_read_only(self.root / "bot.db")
        self.assert_reported(self.root / "bot.db")

    def test_write_only_file(self):
        (self.root / "bot.db").touch()
        mode = (self.root / "bot.db").stat().st_mode
        (self.root / "bot.db").chmod(0o200)
        self.addCleanup((self.root / "bot.db").chmod, mode)
        self.assert_reported(self.root / "bot.db")

    def test_directory_that_cannot_be_created(self):
        self.make_read_only(self.root)
        self.assert_reported(self.root / "data" / "bot.db")

    def test_bot_exits_before_it_starts(self):
        self.make_read_only(self.root)
        with self.assertRaises(SystemExit) as caught:
            self.run_bot(f"sqlite:///{self.root}/bot.db")
        self.assertIn("Cannot write the SQLite database", caught.exception.code)
        self.run.assert_not_called()

    def run_bot(self, url):
        settings = {"DATABASE_URL": url, "DISCORD_BOT_TOKEN": "placeholder"}
        with mock.patch.dict(os.environ, settings), \
                mock.patch("dotenv.load_dotenv"), \
                mock.patch.object(commands.Bot, "run") as self.run:
            runpy.run_path(str(ROOT / "bot.py"), run_name="__main__")


class WritableDatabaseTests(TemporaryDirectoryTestCase):
    def test_no_problem_is_reported(self):
        (self.root / "bot.db").touch()
        for url in (
            f"sqlite:///{self.root}/bot.db",
            f"sqlite:///{self.root}/new/bot.db",
            "sqlite://",
            "sqlite:///:memory:",
            "sqlite:///file:/nonexistent/bot.db?uri=true",
            "postgresql://user@db.example.com/bot",
        ):
            with self.subTest(url=url):
                self.assertIsNone(sqlite_write_problem(url))

    def test_directory_at_the_database_path_is_reported(self):
        (self.root / "bot.db").mkdir()
        problem = sqlite_write_problem(f"sqlite:///{self.root}/bot.db")
        self.assertIn(f"{self.root}/bot.db: that path is a directory", problem)
        self.assertNotIn("\n", problem)

    def test_relative_path_without_a_directory(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        self.assertIsNone(sqlite_write_problem("sqlite:///bot.db"))

    def test_bot_starts(self):
        settings = {
            "DATABASE_URL": f"sqlite:///{self.root}/bot.db",
            "DISCORD_BOT_TOKEN": "placeholder",
        }
        with mock.patch.dict(os.environ, settings), \
                mock.patch("dotenv.load_dotenv"), \
                mock.patch.object(commands.Bot, "run") as run:
            runpy.run_path(str(ROOT / "bot.py"), run_name="__main__")
        run.assert_called_once_with("placeholder")
