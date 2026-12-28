import fnmatch
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LOCAL_FILE_PATTERNS = ("BACKLOG.md", "*-TASK.md", "*.db", "*.db-*", "*.sqlite3", "*.sqlite3-*")
ENV_FILE_PATTERN = "*.env"


def rules(name):
    return (ROOT / name).read_text().splitlines()


class DockerBuildContextTests(unittest.TestCase):
    def assert_excluded_at_any_depth(self, patterns):
        lines = rules(".dockerignore")
        for pattern in patterns:
            with self.subTest(pattern=pattern):
                self.assertIn(f"**/{pattern}", lines)

    def test_local_working_files_are_excluded(self):
        self.assert_excluded_at_any_depth(LOCAL_FILE_PATTERNS)

    def test_env_files_of_any_name_are_excluded(self):
        self.assert_excluded_at_any_depth((ENV_FILE_PATTERN,))

    def test_no_rule_re_includes_them(self):
        self.assertEqual([line for line in rules(".dockerignore") if line.startswith("!")], [])

    @unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs a git checkout")
    def test_no_tracked_file_is_excluded(self):
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.splitlines()
        excluded = [
            path for path in tracked
            if any(
                fnmatch.fnmatchcase(Path(path).name, p)
                for p in (*LOCAL_FILE_PATTERNS, ENV_FILE_PATTERN)
            )
        ]
        self.assertEqual(excluded, [])


@unittest.skipUnless(shutil.which("git"), "needs git")
class GitIgnoreTests(unittest.TestCase):
    def setUp(self):
        # A scratch repository, so that only the tracked rules apply.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        shutil.copy(ROOT / ".gitignore", self.repo)

    def is_ignored(self, path):
        result = subprocess.run(
            ["git", "-c", "core.excludesFile=", "check-ignore", "-q", "--no-index", path],
            cwd=self.repo,
        )
        self.assertIn(result.returncode, (0, 1))
        return result.returncode == 0

    def test_env_files_of_any_name_are_ignored(self):
        for path in (".env", "prod.env", "config/prod.env"):
            with self.subTest(path=path):
                self.assertTrue(self.is_ignored(path))

    def test_database_files_and_their_sidecars_are_ignored(self):
        for name in ("bot.db", "bot.sqlite3"):
            for path in (name, f"{name}-journal", f"{name}-wal", f"{name}-shm", f"sub/{name}-wal"):
                with self.subTest(path=path):
                    self.assertTrue(self.is_ignored(path))

    def test_the_example_file_stays_tracked(self):
        self.assertFalse(self.is_ignored(".env.example"))
