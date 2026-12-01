import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from utils.cache.cache_list import catchlist_cache
from utils.db.catchlist_db import reset_all_catchlist, upsert_catchlist_rank
from utils.schedule import monthly_catchlist_reset


class SQLiteConnection:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            """CREATE TABLE catchlist (
                user_id INTEGER PRIMARY KEY,
                user_name TEXT NOT NULL,
                catchlist_date TEXT NOT NULL,
                catchlist_mons TEXT,
                rank_name TEXT,
                total_exp INTEGER,
                exp_needed INTEGER
            )"""
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def execute(self, query, *args):
        self.db.execute(
            query.replace("::jsonb", ""),
            {str(i): value for i, value in enumerate(args, 1)},
        )

    async def fetchrow(self, query, *args):
        return self.db.execute(
            query.replace("::jsonb", ""),
            {str(i): value for i, value in enumerate(args, 1)},
        ).fetchone()


class MonthlyCatchlistResetTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for target in (
            "utils.db.catchlist_db.pretty_log",
            "utils.cache.catchlist_cache.pretty_log",
        ):
            self.enterContext(patch(target))
        self.conn = SQLiteConnection()
        self.bot = SimpleNamespace(pg_pool=SimpleNamespace(acquire=lambda: self.conn))
        self.conn.db.execute(
            "INSERT INTO catchlist VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                1, "trainer", "old date", '[{"pokemon_name": "Pikachu"}]',
                "old", 20, 10,
            ),
        )
        self.saved_cache = dict(catchlist_cache)
        catchlist_cache.clear()
        catchlist_cache[1] = {"catchlist_date": "old date"}

    def tearDown(self):
        self.conn.db.close()
        catchlist_cache.clear()
        catchlist_cache.update(self.saved_cache)

    async def test_reset_and_next_rank_update_restore_date(self):
        await reset_all_catchlist(self.bot)
        row = dict(self.conn.db.execute("SELECT * FROM catchlist").fetchone())
        self.assertEqual(row["catchlist_date"], "")
        self.assertEqual(row["catchlist_mons"], "[]")
        self.assertEqual(
            (row["rank_name"], row["total_exp"], row["exp_needed"]),
            (None, None, None),
        )
        self.assertEqual((row["user_id"], row["user_name"]), (1, "trainer"))
        self.assertEqual(catchlist_cache, {})

        await upsert_catchlist_rank(self.bot, 1, "trainer", "new date", "new", 5, 15)
        row = dict(self.conn.db.execute("SELECT * FROM catchlist").fetchone())
        self.assertEqual(row["catchlist_date"], "new date")
        self.assertEqual(row["catchlist_mons"], "[]")
        self.assertEqual(
            (row["rank_name"], row["total_exp"], row["exp_needed"]), ("new", 5, 15)
        )
        self.assertEqual(catchlist_cache[1]["catchlist_date"], "new date")
        self.assertEqual(catchlist_cache[1]["catchlist_mons"], [])
        self.assertEqual(catchlist_cache[1]["rank_name"], "new")

    async def test_rank_update_preserves_existing_catchlist_date_and_mons(self):
        await upsert_catchlist_rank(
            self.bot, 1, "trainer", "different date", "new", 5, 15
        )
        row = dict(self.conn.db.execute("SELECT * FROM catchlist").fetchone())
        self.assertEqual(row["catchlist_date"], "old date")
        self.assertEqual(row["catchlist_mons"], '[{"pokemon_name": "Pikachu"}]')
        self.assertEqual(catchlist_cache[1]["catchlist_date"], "old date")

    async def test_rank_update_inserts_new_user_with_date(self):
        await upsert_catchlist_rank(self.bot, 2, "new user", "new date", "new", 5, 15)
        row = dict(
            self.conn.db.execute("SELECT * FROM catchlist WHERE user_id = 2").fetchone()
        )
        self.assertEqual(row["catchlist_date"], "new date")
        self.assertEqual(catchlist_cache[2]["catchlist_mons"], [])

    async def test_reset_failure_propagates_without_success_or_cache_clear(self):
        self.conn.db.execute(
            "CREATE TRIGGER fail_reset BEFORE UPDATE ON catchlist "
            "BEGIN SELECT RAISE(FAIL, 'reset failed'); END"
        )
        with patch.object(monthly_catchlist_reset, "pretty_log") as success_log:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "reset failed"):
                await monthly_catchlist_reset.monthly_catchlist_reset(self.bot)
        success_log.assert_not_called()
        self.assertEqual(catchlist_cache[1]["catchlist_date"], "old date")
        row = dict(self.conn.db.execute("SELECT * FROM catchlist").fetchone())
        self.assertEqual(row["catchlist_date"], "old date")

    async def test_cache_reset_failure_propagates_without_success_log(self):
        with (
            patch(
                "utils.cache.catchlist_cache.reset_catchlist_cache",
                side_effect=RuntimeError("cache reset failed"),
            ),
            patch.object(monthly_catchlist_reset, "pretty_log") as success_log,
        ):
            with self.assertRaisesRegex(RuntimeError, "cache reset failed"):
                await monthly_catchlist_reset.monthly_catchlist_reset(self.bot)
        success_log.assert_not_called()


if __name__ == "__main__":
    unittest.main()
