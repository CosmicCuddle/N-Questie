import copy
import json
import tempfile
import unittest
from pathlib import Path
from quest_manager_editor import Drafts, original, ReviewError
from quest_manager_draft_file import bundle, restore, save, load, fingerprint
from test_quest_manager_editor import fixture

class DraftFileTests(unittest.TestCase):
    def setUp(self):
        self.row = fixture()
        self.row["addon"] = {"PrevQuestID": "12"}
        self.row["relationships"] = {"starts": [{"type": "npc", "id": 7}]}
        self.store = Drafts()
        self.store.put(self.row, dict(original(self.row), LogTitle="Edited local text"))

    def test_roundtrip_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.nqdraft.json"
            before = copy.deepcopy(self.row)
            save(path, [self.row], self.store)
            raw = path.read_bytes()
            self.assertEqual(load(path, [self.row]).get(self.row), self.store.get(self.row))
            self.assertEqual(self.row, before)
            self.assertNotIn(b"PrevQuestID", raw)
            self.assertNotIn(b"generationApproved", raw)
            with self.assertRaises(ReviewError):
                save(path, [self.row], self.store)
            self.assertEqual(path.read_bytes(), raw)
            self.assertFalse(list(path.parent.glob(".nqdraft-*.tmp")))

    def test_source_conflicts(self):
        data = bundle([self.row], self.store)
        for changed in (dict(self.row, addon={"PrevQuestID": "13"}),
                        dict(self.row, source=dict(self.row["source"], LogTitle="New upstream")),
                        dict(self.row, relationships={"starts": []}),
                        dict(self.row, conditionEvidence={"rows": []}),
                        dict(self.row, status="Excluded")):
            with self.assertRaises(ReviewError):
                restore([changed], data)
        with self.assertRaises(ReviewError):
            restore([], data)
        self.assertEqual(len(self.store), 1)

    def test_invalid_and_duplicate_entries(self):
        data = bundle([self.row], self.store)
        for changed in (dict(data, format="unknown"), dict(data, drafts=data["drafts"]*2)):
            with self.assertRaises(ReviewError):
                restore([self.row], changed)
        invalid = copy.deepcopy(data)
        invalid["drafts"][0]["fields"]["MinLevel"] = 1
        with self.assertRaises(ReviewError):
            restore([self.row], invalid)
        invalid = copy.deepcopy(data)
        invalid["drafts"][0]["fields"]["RequiredNpcOrGoCount1"] = -1
        with self.assertRaises(ReviewError):
            restore([self.row], invalid)
        invalid = copy.deepcopy(data)
        invalid["drafts"][0]["generationApproved"] = True
        with self.assertRaises(ReviewError):
            restore([self.row], invalid)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.nqdraft.json"
            path.write_text('{"format":"a","format":"b","drafts":[]}')
            with self.assertRaises(ReviewError):
                load(path, [self.row])
        self.assertEqual(len(self.store), 1)
