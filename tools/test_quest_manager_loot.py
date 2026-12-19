import unittest
from quest_manager_loot import discover, FIELDS
from quest_manager_review import ReviewError


def row(entry, item, ref=0, group=0):
    return dict(dict.fromkeys(FIELDS, 0), Entry=entry, Item=item, Reference=ref,
                GroupId=group, Chance=50, LootMode=1, MinCount=1, MaxCount=1)


class LootTests(unittest.TestCase):
    def fixture(self, cycle=False):
        tables = {
            "reference_loot_template": [row(30, 7), row(40, 1, -30, 2)],
            "creature_loot_template": [row(12, 1, 40)],
            "gameobject_loot_template": [row(13, 7)],
        }
        if cycle:
            tables["reference_loot_template"].append(row(30, 1, 40))
        def query(sql, params):
            table = sql.split(" FROM ")[1].split()[0]
            if table == "creature_template":
                return [{"entry": 99, "name": "NPC", "lootid": 12}]
            if table == "gameobject_template":
                self.assertIn("type IN (3,25)", sql)
                return [{"entry": 99, "name": "Object", "type": 3, "Data1": 13}]
            rows = tables[table]
            self.assertIn("LIMIT 2001", sql)
            if "Reference = 0" in sql:
                return [r for r in rows if r["Item"] in params and not r["Reference"]]
            return [r for r in rows if r["Reference"] in params]
        return query

    def test_nested_and_direct(self):
        result = discover([7], self.fixture())[7]
        self.assertEqual(len(result), 2)
        npc = next(c for c in result if c["owner"]["type"]=="npc")
        self.assertEqual(npc["owner"]["id"], 99)
        self.assertEqual(npc["lootTemplate"], 12)
        self.assertEqual([p["row"]["Entry"] for p in npc["path"]], [12,40,30])
        self.assertEqual(npc["path"][1]["row"]["GroupId"], 2)
        self.assertEqual(npc["availability"], "unverified")
        self.assertTrue(all(c["scope"]=="possible-static-loot" for c in result))

    def test_cycle_and_limit(self):
        with self.assertRaisesRegex(ReviewError, "Cyclic"):
            discover([7], self.fixture(cycle=True))
        with self.assertRaises(ReviewError):
            discover(list(range(1,102)), self.fixture())

    def test_empty_and_missing_owner(self):
        self.assertEqual(discover([], lambda *_: self.fail("unexpected query")), {})
        self.assertEqual(discover([7], lambda *_: []), {7: []})
        def query(sql, params):
            if "FROM creature_loot_template" in sql and "Reference = 0" in sql:
                return [row(12, 7)]
            return []
        self.assertIsNone(discover([7], query)[7][0]["owner"])


if __name__ == "__main__":
    unittest.main()
