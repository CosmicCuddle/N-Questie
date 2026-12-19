"""Parity of packaged map data with the actual pinned addon tables."""
import re
import unittest
from pathlib import Path
from quest_manager_mapdata import OUTDOOR, map_candidate


class MapDataTests(unittest.TestCase):
    def test_runtime_table_parity(self):
        root = Path(__file__).resolve().parents[1]
        zones = (root / "Database/Zones/zoneTables.lua").read_text(encoding="utf-8")
        maps = (root / "Compat/UiMapData.lua").read_text(encoding="utf-8")
        block = zones.split("ZoneDB.private.areaIdToUiMapId = {", 1)[1].split("\n}", 1)[0]
        area = {int(a): int(u) for a, u in re.findall(r"^\s*\[(\d+)\]\s*=\s*(\d+),", block, re.M)}
        sections = [maps.split("QuestieCompat.worldMapData =", 1)[0]]
        sections += [s.split("for id, data in pairs(UiMapData) do", 1)[0]
                     for s in maps.split("local UiMapData =")[1:]]
        self.assertEqual(len(sections), 3)
        bounds = {}
        for section in sections:
            for ui, raw in re.findall(r"\[(\d+)\]\s*=\s*\{([^{}]+)\}", section):
                fields = [re.search(r"\[" + str(i) + r"\]\s*=\s*([^,]+),", raw)
                          for i in range(1, 5)]
                typ = re.search(r'\["mapType"\]\s*=\s*([^,]+),', raw)
                physical = re.search(r'\["instance"\]\s*=\s*([^,]+),', raw)
                if all(fields) and typ and physical:
                    bounds[int(ui)] = (int(typ[1]), int(physical[1]),
                                       *(float(f[1]) for f in fields))
        expected = {}
        for a, ui in area.items():
            entry = bounds.get(ui)
            if entry and entry[0] == 3 and entry[1] in (0, 1, 530, 571) and min(entry[2:4]) > 0:
                expected[a] = (ui, *entry[1:])
        self.assertEqual(OUTDOOR, expected)
        self.assertEqual(OUTDOOR[17][:2], (1413, 1))
        self.assertEqual(OUTDOOR[1519][:2], (1453, 0))
        self.assertNotIn(3456, OUTDOOR)

    def test_map_coordinates_not_dbc_coordinates(self):
        ui, mid, width, height, left, top = OUTDOOR[1519]
        raw = {"map": mid, "position_x": top-height*.75, "position_y": left-width*.25}
        point = {"areaId": 1519, "mapPercentX": 20, "mapPercentY": 70}
        result = map_candidate(raw, point)
        self.assertEqual((result["uiMapID"], result["questiePercentX"], result["questiePercentY"]),
                         (1453, 25.0, 75.0))
        self.assertEqual((result["deltaPercentX"], result["deltaPercentY"]), (5.0, 5.0))
        self.assertEqual(result["questieMapStatus"], "candidate only")
        self.assertNotIn("uiMapID", map_candidate(dict(raw, map=1), point))
        self.assertNotIn("uiMapID", map_candidate(raw, dict(point, areaId=999999)))
        self.assertEqual(map_candidate(dict(raw, position_y=left+width), point)["questieMapStatus"],
                         "outside Questie map bounds")
