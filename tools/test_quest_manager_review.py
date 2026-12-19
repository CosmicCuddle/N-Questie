import tempfile
import unittest
from pathlib import Path

from quest_manager_review import EXCLUDED, QUEST_FIELDS, ADDON_FIELDS, parse_ids, read_snapshot, preview, ReviewError


class ReviewTests(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(parse_ids("2001, 1207-1209\n1207"), [1207, 1208, 1209, 2001])
        for text in ("", "0", "-1", "2-1", "1-101", "1;DROP", "16777216"):
            with self.subTest(text=text), self.assertRaises(ReviewError):
                parse_ids(text)

    def test_protected(self):
        rows = preview([30000, 30010, 66018, 2001], {}, {}, {}, set())
        self.assertEqual([r["status"] for r in rows], ["Excluded"]*3 + ["Unverified"])
        self.assertEqual(len(EXCLUDED), 31)

    def fixture(self, duplicate=False):
        def insert(table, fields, data):
            values = ",".join("'" + str(data.get(k, 0)) + "'" if k.startswith("Log") else str(data.get(k, 0)) for k in fields)
            return "INSERT INTO " + chr(96) + table + chr(96) + " (" + ",".join(chr(96)+k+chr(96) for k in fields) + ") VALUES\n(" + values + ");\n"
        row = {"ID": 2001, "LogTitle": "Synthetic quest", "LogDescription": "Review only",
               "MinLevel": 12, "QuestLevel": -1, "RequiredNpcOrGo1": 7,
               "RequiredNpcOrGoCount1": 8, "RequiredNpcOrGo2": -7,
               "RequiredNpcOrGoCount2": 2, "RequiredItemId1": 7,
               "RequiredItemCount1": 3, "StartItem": 8}
        q = insert("quest_template", QUEST_FIELDS, row)
        return q + (q if duplicate else "") + insert("quest_template_addon", ADDON_FIELDS, {"ID": 2001}) + insert("creature_queststarter", ("id", "quest"), {"id": 7, "quest": 2001})

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.sql"
            path.write_text(self.fixture(), encoding="utf8")
            before = path.read_bytes()
            rows = preview([2001, 2002, 66001], *read_snapshot(path, [2001, 2002, 66001]))
            first = rows[0]
            self.assertEqual(first["source"]["QuestLevel"], "-1")
            self.assertEqual(first["objectives"], [
                {"type": "npc-credit", "id": 7, "count": 8, "sourceSlot": 1},
                {"type": "gameobject", "id": 7, "count": 2, "sourceSlot": 2},
                {"type": "item", "id": 7, "count": 3, "sourceSlot": 1}])
            self.assertEqual(first["relationships"]["starts"], [{"type": "npc", "id": 7}])
            self.assertEqual(first["status"], "Review required")
            self.assertEqual(rows[1]["status"], "Unverified")
            self.assertEqual(rows[2]["status"], "Excluded")
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(ReviewError):
                read_snapshot(path, [2001], lambda: True)
            path.write_text(self.fixture(duplicate=True), encoding="utf8")
            with self.assertRaises(ReviewError):
                read_snapshot(path, [2001])


if __name__ == "__main__":
    unittest.main()
