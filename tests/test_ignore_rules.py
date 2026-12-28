import fnmatch
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LOCAL_FILE_PATTERNS = ("BACKLOG.md", "*-TASK.md", "*.db", "*.db-*", "*.sqlite3", "*.sqlite3-*")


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

    def test_no_rule_re_includes_them(self):
        self.assertEqual([line for line in rules(".dockerignore") if line.startswith("!")], [])

    @unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs a git checkout")
    def test_no_tracked_file_is_excluded(self):
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.splitlines()
        excluded = [
            path for path in tracked
            if any(fnmatch.fnmatchcase(Path(path).name, p) for p in LOCAL_FILE_PATTERNS)
        ]
        self.assertEqual(excluded, [])
