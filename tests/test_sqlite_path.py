import os
import tempfile
import unittest

from database.sqlite_path import ensure_sqlite_directory


class EnsureSqliteDirectoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)

    def test_creates_missing_parent_directories(self):
        ensure_sqlite_directory(f"sqlite:///{self.root}/a/b/bot.db")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "a", "b")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "a", "b", "bot.db")))

    def test_query_string_is_not_part_of_the_path(self):
        ensure_sqlite_directory(f"sqlite:///{self.root}/q/bot.db?timeout=5")
        self.assertEqual(os.listdir(self.root), ["q"])

    def test_nothing_is_created_for_urls_without_a_directory_to_make(self):
        for url in (
            "sqlite://",
            "sqlite:///:memory:",
            "sqlite:///bot.db",
            "sqlite:///file:sub/bot.db?uri=true",
            "postgresql://user@db.example.com/sub/bot",
        ):
            with self.subTest(url=url):
                ensure_sqlite_directory(url)
                self.assertEqual(os.listdir(self.root), [])
