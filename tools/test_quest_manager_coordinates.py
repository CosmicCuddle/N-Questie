import struct
import tempfile
import unittest
from pathlib import Path
from quest_manager_coordinates import attach, candidates, read_bounds
from quest_manager_review import ReviewError


def fixture(rows):
    return struct.pack("<4s4I", b"WDBC", len(rows), 11, 44, 1) + b"".join(
        struct.pack("<4I4f3i", *r) for r in rows) + bytes(1)


class CoordinateTests(unittest.TestCase):
    def test_axes_map_overlap(self):
        rows = [(1, 0, 5, 100, -100, 200, 0), (2, 0, 6, 50, -50, 200, 0)]
        raw = {"map": 0, "position_x": 150, "position_y": 25}
        self.assertEqual([(p["areaId"], p["mapPercentX"], p["mapPercentY"])
                          for p in candidates(raw, rows)], [(5, 37.5, 25.0), (6, 25.0, 25.0)])
        self.assertEqual(candidates(dict(raw, map=2), rows), [])
        self.assertEqual(candidates(dict(raw, position_y=1000), rows), [])
        self.assertEqual(candidates(dict(raw, position_x=float("nan")), rows), [])

    def test_local_dbc(self):
        row = (1, 0, 5, 0, 100, -100, 200, 0, -1, 0, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "WorldMapArea.dbc"
            data = fixture([row, (2, 0, 6, 0, 100, -100, 200, 0, -1, 2, 0)])
            path.write_bytes(data)
            digest, rows = read_bounds(path)
            self.assertEqual(len(digest), 64)
            self.assertEqual(len(rows), 1)
            spawn = {"raw": {"map": 0, "position_x": 150, "position_y": 25},
                     "coordinateStatus": "unconverted", "availability": "unverified"}
            record = {"status": "Review required", "issues": [],
                      "dependencies": [{"spawns": [spawn]}]}
            attach([record], path)
            self.assertEqual(spawn["coordinateStatus"], "candidate")
            self.assertEqual(spawn["availability"], "unverified")
            self.assertNotIn("uiMapID", spawn["mapCandidates"][0])
            self.assertEqual(path.read_bytes(), data)
            with self.assertRaises(ReviewError):
                attach([record], path, lambda: True)
            for bad in (b"bad", data[:-1], fixture([row, row])):
                path.write_bytes(bad)
                with self.assertRaises(ReviewError):
                    read_bounds(path)
