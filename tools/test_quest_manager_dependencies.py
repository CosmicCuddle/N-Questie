import unittest
from quest_manager_dependencies import collect, SPAWN_FIELDS
from quest_manager_review import ReviewError


def record():
    return {"id": 101, "status": "Review required", "source":
            dict(StartItem="8", **{f"ItemDrop{i}": "0" for i in range(1, 5)}),
            "relationships": {"starts": [{"type": "npc", "id": 7}], "ends": []},
            "objectives": [{"type": "npc-credit", "id": 7}, {"type": "gameobject", "id": 7},
                           {"type": "item", "id": 7}],
            "issues": ["Entity names, item sources and spawn coordinates not yet collected."]}


class DependencyTests(unittest.TestCase):
    def test_typed_entities_and_alternate_spawns(self):
        calls = []
        def query(sql, params):
            calls.append((sql, params))
            if "_loot_template" in sql:
                return []
            if "FROM item_template" in sql and "startquest IN" in sql:
                return [{"entry": 9, "name": "Starts quest", "startquest": 101}]
            if "FROM item_template" in sql:
                return [{"entry": i, "name": "Item", "startquest": 101 if i == 9 else 0, "class":12, "subclass":0} for i in params]
            if "FROM creature_template" in sql:
                return [{"entry": 7, "name": "NPC", "lootid": 12, "minlevel":10, "maxlevel":12, "rank":1, "faction":35, "npcflag":2}]
            if "FROM gameobject_template" in sql:
                return [{"entry": 7, "name": "Object", "type": 3, "Data1": 13}]
            if "FROM creature WHERE" in sql:
                self.assertEqual(params, (7, 7, 7))
                return [dict(dict.fromkeys(SPAWN_FIELDS, 1), guid=22, id1=5, id2=7, id3=0)]
            if "FROM gameobject WHERE" in sql:
                return [dict(dict.fromkeys(SPAWN_FIELDS, 1), guid=22, id=7)]
            raise AssertionError(sql)
        result = collect([record()], query)[0]
        entities = {(x["type"], x["id"]): x for x in result["dependencies"]}
        self.assertEqual(set(entities), {("npc", 7), ("gameobject", 7), ("item", 7),
                                          ("item", 8), ("item", 9)})
        self.assertIn({"type": "item", "id": 9}, result["relationships"]["starts"])
        self.assertEqual(entities["npc", 7]["template"]["minlevel"], 10)
        self.assertEqual(entities["npc", 7]["template"]["maxlevel"], 12)
        self.assertEqual(entities["npc", 7]["template"]["rank"], 1)
        self.assertEqual(entities["npc", 7]["template"]["faction"], 35)
        self.assertEqual(entities["npc", 7]["template"]["npcflag"], 2)
        self.assertEqual(entities["item", 7]["template"]["class"], 12)
        self.assertEqual(entities["item", 7]["template"]["subclass"], 0)
        self.assertEqual(entities["npc", 7]["spawns"][0]["raw"]["id2"], 7)
        self.assertEqual(entities["npc", 7]["spawns"][0]["raw"]["zoneId"], 1)
        self.assertEqual(entities["gameobject", 7]["template"]["Data1"], 13)
        self.assertEqual(entities["gameobject", 7]["spawns"][0]["raw"]["guid"], 22)
        self.assertEqual(entities["npc", 7]["spawns"][0]["coordinateStatus"], "unconverted")
        self.assertEqual(entities["npc", 7]["spawns"][0]["availability"], "unverified")
        self.assertTrue(all("LIMIT 2001" in sql for sql, _ in calls))

    def test_missing_and_invalid(self):
        result = collect([record()], lambda *_: [])[0]
        self.assertTrue(all(x["status"] == "Unverified" for x in result["dependencies"]))
        broken = record()
        broken["source"]["StartItem"] = "-1"
        with self.assertRaises(ReviewError):
            collect([broken], lambda *_: [])

    def test_nonfinite_coordinates(self):
        def query(sql, params):
            if "FROM creature_template" in sql:
                return [{"entry": 7, "name": "NPC", "lootid": 0, "minlevel":10, "maxlevel":12, "rank":0, "faction":35, "npcflag":0}]
            if "FROM creature WHERE" in sql:
                return [dict(dict.fromkeys(SPAWN_FIELDS, 1), guid=1, id1=7, id2=0,
                             id3=0, position_x=float("inf"))]
            return []
        result = collect([record()], query)[0]
        npc = next(x for x in result["dependencies"] if x["type"] == "npc")
        self.assertEqual(npc["spawns"][0]["coordinateStatus"], "invalid")
        self.assertNotIn("position_x", npc["spawns"][0]["raw"])


if __name__ == "__main__":
    unittest.main()
