import tempfile
import unittest
from pathlib import Path
from quest_manager_db import ConnectionInput, read_world, verify_grants, ReviewError
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS

GRANTS = ["GRANT USAGE ON *.* TO \x60reader\x60@\x60localhost\x60",
          "GRANT SELECT ON \x60world_test\x60.* TO \x60reader\x60@\x60localhost\x60"]


class Fake:
    def __init__(self, grants=GRANTS, tls="TLS_AES_128_GCM_SHA256", fail=False):
        self.grants, self.tls, self.fail = grants, tls, fail
        self.calls = []
        self.closed = self.rolled_back = self.cursor_closed = False

    def cursor(self):
        return self

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        self.rows = []
        if sql.startswith("SHOW SESSION"):
            self.rows = [{"Value": self.tls}]
        elif sql.startswith("SELECT CURRENT_USER"):
            self.rows = [{"account": "reader@localhost", "db": "world_test"}]
        elif sql.startswith("SHOW GRANTS"):
            self.rows = [{"Grant": g} for g in self.grants]
        elif "FROM quest_template WHERE" in sql:
            if self.fail:
                raise RuntimeError("secret-not-for-report")
            row = dict.fromkeys(QUEST_FIELDS, 0)
            row.update(ID=2001, LogTitle="Test", LogDescription="Synthetic", QuestLevel=-1,
                       RequiredNpcOrGo1=7, RequiredNpcOrGoCount1=2)
            self.rows = [row]
        elif "FROM quest_template_addon WHERE" in sql:
            self.rows = [dict(dict.fromkeys(ADDON_FIELDS, 0), ID=2001)]
        elif "FROM creature_queststarter WHERE" in sql:
            self.rows = [{"id": 7, "quest": 2001}]

    def fetchmany(self, n):
        return self.rows[:n]

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class DirectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        ca = Path(self.temp.name) / "synthetic.pem"
        ca.write_text("not a real certificate; fake transport only")
        self.profile = ConnectionInput("localhost", 3306, "world_test", "reader", str(ca), "secret")

    def test_permissions(self):
        verify_grants(GRANTS, "world_test")
        for grant in ("GRANT SELECT ON *.* TO 'reader'@'localhost'",
                      "GRANT SELECT, UPDATE ON world_test.* TO 'reader'@'localhost'",
                      "GRANT SELECT ON world_test.* TO 'reader'@'localhost' WITH GRANT OPTION",
                      "GRANT 'role'@'%' TO 'reader'@'localhost'",
                      "GRANT SELECT ON characters.* TO 'reader'@'localhost'"):
            with self.subTest(grant=grant), self.assertRaises(ReviewError):
                verify_grants(GRANTS + [grant], "world_test")

    def test_read(self):
        fake = Fake()
        rows = read_world(self.profile, [2001, 30000], connect=lambda _: fake)
        self.assertEqual(rows[0]["source"]["QuestLevel"], "-1")
        self.assertEqual(rows[0]["status"], "Review required")
        self.assertEqual(rows[1]["status"], "Excluded")
        self.assertTrue(fake.rolled_back and fake.closed)
        queries = [(sql, p) for sql, p in fake.calls if " WHERE " in sql]
        self.assertEqual(len(queries), 10)
        self.assertTrue(all(params == (2001,) for _, params in queries[:7]))
        self.assertEqual(queries[7][1], (7,))
        self.assertEqual(queries[8][1], (7, 7, 7))
        self.assertEqual(queries[9][1], (19, 2001))
        self.assertEqual(rows[0]["conditionEvidence"]["eligibility"], "unverified")
        self.assertIn(("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY", ()), fake.calls)
        self.assertNotIn("secret", repr(self.profile))

    def test_rejection_cleanup(self):
        for fake in (Fake(tls=""), Fake(grants=["GRANT ALL PRIVILEGES ON *.* TO 'reader'@'localhost'"])):
            with self.assertRaises(ReviewError):
                read_world(self.profile, [2001], connect=lambda _: fake)
            self.assertTrue(fake.closed)
            self.assertFalse(any(" WHERE " in sql for sql, _ in fake.calls))
        fake = Fake(fail=True)
        with self.assertRaises(ReviewError) as error:
            read_world(self.profile, [2001], connect=lambda _: fake)
        self.assertNotIn("secret-not-for-report", str(error.exception))
        self.assertTrue(fake.rolled_back and fake.closed)

    def test_cancel_and_excluded(self):
        def never(_):
            self.fail("Connection must not open")
        with self.assertRaises(ReviewError):
            read_world(self.profile, [2001], lambda: True, connect=never)
        self.assertEqual(read_world(self.profile, [30000], connect=never)[0]["status"], "Excluded")

    def test_driver_hook_exists(self):
        from pymysql.connections import Connection
        self.assertTrue(callable(Connection._request_authentication))


if __name__ == "__main__":
    unittest.main()
