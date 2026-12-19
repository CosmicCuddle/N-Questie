import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch
from quest_manager_editor import Drafts, original, ReviewError
from quest_manager_master import save, load, select, select_with_revision, prepare
from test_quest_manager_editor import fixture

class MasterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.row = fixture()
        self.row["id"], self.row["source"]["ID"] = 2002, "2002"
        self.drafts = Drafts()
        self.drafts.put(self.row, dict(original(self.row), LogTitle="New title"))
        self.first = self.root / "one.nqmaster.json"

    def test_roundtrip_revision_and_backup(self):
        first = save(self.first, [self.row], self.drafts)
        before = self.first.read_bytes()
        rows, drafts, rev = select(self.first, [2002])
        self.assertEqual(rev, 1)
        self.assertEqual(rows, [self.row])
        self.assertEqual(drafts.get(rows[0]), self.drafts.get(self.row))
        self.assertEqual(first["records"][0]["approvedOverrides"], {})
        second_row = fixture()
        second_row["id"], second_row["source"]["ID"] = 2003, "2003"
        second = self.root / "two.nqmaster.json"
        doc = save(second, [second_row], Drafts(), self.first)
        self.assertEqual(doc["revision"], 2)
        self.assertEqual(doc["parentSha256"], first["sha256"])
        self.assertEqual(len(doc["records"]), 2)
        self.assertEqual(self.first.read_bytes(), before)
        self.assertEqual((self.root / (second.name+".previous.nqmaster.json")).read_bytes(), before)
        self.assertEqual(load(second)[0], doc)

    def test_conflict_integrity_and_backup_failure(self):
        save(self.first, [self.row], self.drafts)
        before = self.first.read_bytes()
        second = self.root / "two.nqmaster.json"
        with self.assertRaises(ReviewError):
            save(second, [self.row], Drafts(), self.first)
        self.assertFalse(second.exists())
        row = fixture()
        row["id"], row["source"]["ID"] = 2003, "2003"
        with patch("quest_manager_master.publish", side_effect=ReviewError("backup failure")):
            with self.assertRaises(ReviewError):
                save(second, [row], Drafts(), self.first)
        self.assertEqual(self.first.read_bytes(), before)
        self.assertFalse(second.exists())
        doc = json.loads(before)
        doc["records"][0]["approvedOverrides"] = {"LogTitle": "unsafe"}
        self.first.write_text(json.dumps(doc))
        with self.assertRaises(ReviewError):
            load(self.first)

    def test_typed_entities_and_excluded(self):
        self.row["dependencies"] = [{"type": "npc", "id": 7, "template": {"entry": 7}},
                                    {"type": "item", "id": 7, "template": {"entry": 7}}]
        doc = prepare([self.row], self.drafts)
        self.assertEqual(set(doc["entities"]), {"npc:7", "item:7"})
        with self.assertRaises(ReviewError):
            prepare([{"id": 66001, "status": "Excluded"}], Drafts())

    def test_guarded_pending_edits_and_revert(self):
        first = save(self.first, [self.row], self.drafts)
        rows, edits, rev, parent = select_with_revision(self.first, [2002])
        edits.put(rows[0], dict(original(rows[0]), LogTitle="Revised title"))
        second = self.root / "two.nqmaster.json"
        updated = save(second, rows, edits, self.first, expected_parent=parent)
        self.assertEqual(updated["records"][0]["sourceReview"], first["records"][0]["sourceReview"])
        self.assertEqual(updated["records"][0]["proposedOverrides"]["LogTitle"], {"before": "Original", "after": "Revised title"})
        self.assertEqual(updated["records"][0]["approvedOverrides"], {})
        self.assertEqual(load(self.first)[0], first)
        with self.assertRaises(ReviewError):
            save(self.root / "stale.nqmaster.json", rows, Drafts(), second, expected_parent=parent)
        rows, edits, _, parent = select_with_revision(second, [2002])
        edits.discard(rows[0])
        third = save(self.root / "three.nqmaster.json", rows, edits, second, expected_parent=parent)
        self.assertEqual(third["records"][0]["proposedOverrides"], {})
        self.assertEqual(third["revision"], 3)

    def test_changed_source_refused_even_with_matching_parent(self):
        first = save(self.first, [self.row], self.drafts)
        self.row["source"]["MinLevel"] = "13"
        with self.assertRaises(ReviewError):
            save(self.root / "conflict.nqmaster.json", [self.row], self.drafts, self.first, expected_parent=first["sha256"])
        self.assertEqual(load(self.first)[0], first)
