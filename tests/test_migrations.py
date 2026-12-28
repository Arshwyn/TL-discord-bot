import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from database.models import Base

ROOT = Path(__file__).resolve().parent.parent
HEAD = "f2b55cd91877"
REVISIONS = [
    "03eafc596107",
    "e199f62d1f22",
    "a451f2df14a8",
    "a3547e585507",
    "231f07ea87c4",
    "c2df8780f12b",
    HEAD,
]

# The schema as it was before the first revision, written out independently of the migrations.
ORIGINAL_SCHEMA = (
    """CREATE TABLE user_profiles (
        discord_id BIGINT NOT NULL, build_name VARCHAR(50) NOT NULL,
        build_type VARCHAR(20) NOT NULL, ingame_name VARCHAR(50) NOT NULL,
        primary_weapon VARCHAR(50), secondary_weapon VARCHAR(50), gear_score INTEGER NOT NULL,
        static_group VARCHAR(50), gear_screenshot_url VARCHAR(255),
        loot_wins INTEGER DEFAULT '0' NOT NULL, PRIMARY KEY (discord_id, build_name))""",
    """CREATE TABLE guild_events (
        id INTEGER NOT NULL, name VARCHAR(100) NOT NULL, description VARCHAR(500),
        start_time DATETIME NOT NULL, recurrence_days INTEGER NOT NULL,
        requires_rsvp BOOLEAN NOT NULL, channel_id BIGINT, voice_channel_id BIGINT,
        notify_schedule VARCHAR(100) NOT NULL, notifies_sent VARCHAR(100) NOT NULL,
        is_completed BOOLEAN NOT NULL, is_posted BOOLEAN NOT NULL, message_id BIGINT,
        PRIMARY KEY (id))""",
    """CREATE TABLE event_attendance (
        id INTEGER NOT NULL, event_id INTEGER NOT NULL, discord_id BIGINT NOT NULL,
        status VARCHAR(20) NOT NULL, selected_role VARCHAR(50), PRIMARY KEY (id),
        FOREIGN KEY(event_id) REFERENCES guild_events (id) ON DELETE CASCADE)""",
    """CREATE TABLE attendance_records (
        id INTEGER NOT NULL, event_id INTEGER NOT NULL, event_name VARCHAR(100) NOT NULL,
        event_date DATETIME NOT NULL, discord_id BIGINT NOT NULL,
        ingame_name VARCHAR(50) NOT NULL, signup_status VARCHAR(20) NOT NULL,
        actual_presence VARCHAR(20) NOT NULL, PRIMARY KEY (id))""",
    """CREATE TABLE loot_items (
        id INTEGER NOT NULL, item_name VARCHAR(100) NOT NULL, image_url VARCHAR(255),
        message_id BIGINT, channel_id BIGINT, is_closed BOOLEAN NOT NULL,
        created_at DATETIME NOT NULL, winner_id BIGINT, PRIMARY KEY (id), UNIQUE (message_id))""",
    """CREATE TABLE loot_rolls (
        id INTEGER NOT NULL, loot_item_id INTEGER NOT NULL, discord_id BIGINT NOT NULL,
        roll_type VARCHAR(20) NOT NULL, PRIMARY KEY (id),
        FOREIGN KEY(loot_item_id) REFERENCES loot_items (id) ON DELETE CASCADE)""",
    """CREATE TABLE bot_config (
        setting_key VARCHAR(50) NOT NULL, setting_value VARCHAR(255) NOT NULL,
        PRIMARY KEY (setting_key))""",
)

SEED = (
    "INSERT INTO user_profiles (discord_id, build_name, build_type, ingame_name, gear_score, loot_wins)"
    " VALUES (1, 'tank', 'PvE', 'one', 10, 1), (1, 'dps', 'PvP', 'one', 20, 2),"
    " (2, 'heal', 'PvE', 'two', 30, 0)",
    "INSERT INTO guild_events (id, name, start_time, recurrence_days, requires_rsvp,"
    " notify_schedule, notifies_sent, is_completed, is_posted)"
    " VALUES (1, 'raid', '2026-01-01 20:00:00', 0, 1, '60', '', 0, 0)",
    "INSERT INTO event_attendance (event_id, discord_id, status)"
    " VALUES (1, 1, 'tentative'), (1, 2, 'attending')",
    "INSERT INTO loot_items (id, item_name, message_id, is_closed, created_at, winner_id)"
    " VALUES (1, 'sword', 100, 1, '2026-01-01 21:00:00', 1)",
    "INSERT INTO loot_rolls (loot_item_id, discord_id, roll_type) VALUES (1, 1, 'need')",
    "INSERT INTO bot_config VALUES ('ping_role_1', '123')",
)


def alembic_config():
    # Built without alembic.ini so that the tests do not reconfigure logging.
    config = Config()
    config.set_main_option("script_location", str(ROOT / "alembic"))
    return config


class MigrationTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "bot.db"
        self.url = f"sqlite:///{self.path}"
        patcher = mock.patch.dict(os.environ, {"DATABASE_URL": self.url})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.engine = sa.create_engine(self.url)
        self.addCleanup(self.engine.dispose)

    def reset(self):
        self.engine.dispose()
        self.path.unlink(missing_ok=True)

    def upgrade(self, revision="head"):
        command.upgrade(alembic_config(), revision)

    def execute(self, *statements):
        with self.engine.begin() as connection:
            for statement in statements:
                connection.exec_driver_sql(statement)

    def query(self, statement):
        with self.engine.connect() as connection:
            return [tuple(row) for row in connection.exec_driver_sql(statement)]

    def revision(self):
        return self.query("SELECT version_num FROM alembic_version")

    def seed_original(self):
        self.execute(*ORIGINAL_SCHEMA, *SEED)

    def table_names(self):
        return [name for (name,) in self.query(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]

    def definitions(self):
        return self.query("SELECT name, sql FROM sqlite_master ORDER BY name")

    def rows(self):
        return {
            name: sorted(self.query(f"SELECT * FROM {name}"), key=repr)
            for name in self.table_names() if name != "alembic_version"
        }

    def assert_matches_models(self):
        inspector = sa.inspect(self.engine)
        self.assertEqual(
            set(inspector.get_table_names()) - {"alembic_version"}, set(Base.metadata.tables)
        )
        dialect = self.engine.dialect
        for name, table in Base.metadata.tables.items():
            with self.subTest(table=name):
                self.assertEqual(
                    {c["name"]: (c["type"].compile(dialect), c["nullable"])
                     for c in inspector.get_columns(name)},
                    {c.name: (c.type.compile(dialect), c.nullable) for c in table.columns},
                )
                self.assertEqual(
                    set(inspector.get_pk_constraint(name)["constrained_columns"]),
                    {c.name for c in table.primary_key.columns},
                )
                self.assertEqual(
                    {tuple(u["column_names"]) for u in inspector.get_unique_constraints(name)},
                    {tuple(c.name for c in u.columns) for u in table.constraints
                     if isinstance(u, sa.UniqueConstraint)},
                )
                self.assertEqual(
                    {(tuple(f["constrained_columns"]), f["referred_table"],
                      tuple(f["referred_columns"]), f["options"].get("ondelete"))
                     for f in inspector.get_foreign_keys(name)},
                    {((f.parent.name,), f.column.table.name, (f.column.name,), f.ondelete)
                     for f in table.foreign_keys},
                )

    def assert_seed_carried_forward(self):
        self.assertEqual(self.revision(), [(HEAD,)])
        self.assert_matches_models()
        self.assertEqual(
            self.query("SELECT * FROM loot_priority ORDER BY discord_id"), [(1, 2, 0), (2, 0, 0)]
        )
        self.assertEqual(
            self.query("SELECT status FROM event_attendance ORDER BY discord_id"),
            [("absent",), ("attending",)],
        )
        self.assertEqual(self.query("SELECT COUNT(*) FROM user_profiles"), [(3,)])
        self.assertEqual(self.query("SELECT item_name, winner_id FROM loot_items"), [("sword", 1)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM loot_rolls"), [(1,)])
        self.assertEqual(self.query("SELECT game_type FROM guild_events"), [("PvE",)])
        self.assertEqual(self.query("SELECT setting_value FROM bot_config"), [("123",)])


class EmptyDatabaseTests(MigrationTestCase):
    def test_upgrade_builds_the_model_schema(self):
        self.upgrade()
        self.assertEqual(self.revision(), [(HEAD,)])
        self.assert_matches_models()

    def test_command_line_upgrade_builds_the_schema(self):
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT, check=True, capture_output=True,
        )
        self.assert_matches_models()

    def test_second_upgrade_changes_nothing(self):
        self.upgrade()
        before = (self.definitions(), self.rows(), self.revision())
        self.upgrade()
        self.assertEqual((self.definitions(), self.rows(), self.revision()), before)


class ExistingDatabaseTests(MigrationTestCase):
    def seed_current(self):
        Base.metadata.create_all(self.engine)
        self.execute(
            "INSERT INTO user_profiles (discord_id, build_name, build_type, ingame_name, gear_score)"
            " VALUES (1, 'tank', 'PvE', 'one', 10)",
            "INSERT INTO loot_priority VALUES (1, 2, 1)",
            "INSERT INTO loot_items (id, item_name, message_id, is_closed, created_at,"
            " winner_penalized, is_archived)"
            " VALUES (1, 'sword', 100, 0, '2026-01-01 21:00:00', 0, 0)",
        )

    def test_database_already_at_head_is_unchanged(self):
        self.seed_current()
        command.stamp(alembic_config(), HEAD)
        before = (self.definitions(), self.rows(), self.revision())
        self.upgrade()
        self.assertEqual((self.definitions(), self.rows(), self.revision()), before)

    def test_unstamped_database_with_the_current_schema_keeps_its_rows(self):
        self.seed_current()
        before = self.rows()
        self.upgrade()
        self.assertEqual(self.revision(), [(HEAD,)])
        self.assert_matches_models()
        self.assertEqual(self.rows(), before)

    def test_upgrade_from_the_original_schema(self):
        self.seed_original()
        self.upgrade()
        self.assert_seed_carried_forward()
        self.assertEqual(self.query("SELECT winner_penalized FROM loot_items"), [(0,)])

    def test_upgrade_from_each_revision(self):
        for index, revision in enumerate(REVISIONS[:-1]):
            with self.subTest(revision=revision):
                self.reset()
                self.seed_original()
                self.upgrade(revision)
                penalized = index >= REVISIONS.index("a451f2df14a8")
                if penalized:
                    self.execute("UPDATE loot_items SET winner_penalized = 1")
                self.upgrade()
                self.assert_seed_carried_forward()
                self.assertEqual(
                    self.query("SELECT winner_roll_type FROM loot_items"),
                    [("need" if penalized else None,)],
                )


class PartlyAppliedRevisionTests(MigrationTestCase):
    def test_each_revision_can_run_again_over_its_own_changes(self):
        previous = "base"
        for revision in REVISIONS:
            with self.subTest(revision=revision):
                self.reset()
                self.seed_original()
                self.upgrade(revision)
                # The schema changes are in place but the revision was never recorded.
                command.stamp(alembic_config(), previous, purge=True)
                self.upgrade()
                self.assert_seed_carried_forward()
            previous = revision

    def test_leftover_temporary_table_from_an_interrupted_rebuild(self):
        for revision, table in (("a451f2df14a8", "loot_items"), ("c2df8780f12b", "user_profiles")):
            with self.subTest(table=table):
                self.reset()
                self.seed_original()
                self.upgrade(revision)
                self.execute(f"CREATE TABLE _alembic_tmp_{table} (id INTEGER)")
                self.upgrade()
                self.assert_seed_carried_forward()

    def test_priority_rows_already_carried_are_not_duplicated_or_overwritten(self):
        self.seed_original()
        self.upgrade("c2df8780f12b")
        self.execute(
            "CREATE TABLE loot_priority (discord_id BIGINT NOT NULL,"
            " need_wins INTEGER DEFAULT '0' NOT NULL,"
            " alt_want_wins INTEGER DEFAULT '0' NOT NULL, PRIMARY KEY (discord_id))",
            "INSERT INTO loot_priority VALUES (1, 2, 0)",
        )
        self.upgrade()
        self.assert_seed_carried_forward()


class OfflineSqlTests(MigrationTestCase):
    def test_sql_is_generated_without_a_database_connection(self):
        script = io.StringIO()
        config = Config(output_buffer=script)
        config.set_main_option("script_location", str(ROOT / "alembic"))
        command.upgrade(config, "base:a451f2df14a8", sql=True)
        self.assertFalse(self.path.exists())

        # The script has to work when applied by hand to an empty database.
        connection = self.engine.raw_connection()
        try:
            connection.driver_connection.executescript(script.getvalue())
        finally:
            connection.close()
        self.assertEqual(self.revision(), [("a451f2df14a8",)])
        self.upgrade()
        self.assert_matches_models()


class RevisionHistoryTests(unittest.TestCase):
    def test_revision_chain_is_unchanged(self):
        script = ScriptDirectory.from_config(alembic_config())
        self.assertEqual([r.revision for r in script.walk_revisions()][::-1], REVISIONS)
        self.assertEqual(script.get_heads(), [HEAD])
