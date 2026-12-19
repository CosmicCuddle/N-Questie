import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from quest_manager_editor import Drafts, original, ReviewError
from quest_manager_draft_file import save as save_draft, load as load_draft
from quest_manager_generate import save as save_candidate
from quest_manager_backup import backup, inspect, restore
from test_quest_manager_editor import fixture

class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.row = fixture()
        self.row["id"], self.row["source"]["ID"] = 2002, "2002"
        self.drafts = Drafts()
        self.drafts.put(self.row, dict(original(self.row), LogTitle="Edited title"))
        self.source = self.root / "original.nqdraft.json"
        save_draft(self.source, [self.row], self.drafts)
        self.archive = self.root / "copy.nqbackup.json"

    def test_exact_roundtrip_no_overwrite(self):
        backup(self.source, self.archive)
        original_bytes = self.source.read_bytes()
        self.assertEqual(inspect(self.archive), ("draft", original_bytes))
        target = self.root / "recovered.nqdraft.json"
        restore(self.archive, target)
        self.assertEqual(target.read_bytes(), original_bytes)
        self.assertEqual(load_draft(target, [self.row]).get(self.row), self.drafts.get(self.row))
        for action in (lambda: backup(self.source, self.archive), lambda: restore(self.archive, target)):
            with self.assertRaises(ReviewError):
                action()
        self.assertEqual(target.read_bytes(), original_bytes)
        self.assertFalse(list(self.root.glob(".nqbackup-*.tmp")))

    def test_candidate_roundtrip_and_wrong_type(self):
        candidate = self.root / "title.nqcandidate.lua"
        save_candidate(candidate, [self.row], self.drafts)
        backup(candidate, self.archive)
        target = self.root / "recovered.nqcandidate.lua"
        self.assertEqual(restore(self.archive, target), "candidate")
        self.assertEqual(target.read_bytes(), candidate.read_bytes())
        with self.assertRaises(ReviewError):
            restore(self.archive, self.root / "NQuestieCustomQuestData.lua")
        with self.assertRaises(ReviewError):
            restore(self.archive, self.root / "wrong.nqdraft.json")

    def test_corruption_and_write_failure(self):
        backup(self.source, self.archive)
        doc = json.loads(self.archive.read_text())
        doc["payload"] = base64.b64encode(b"corrupt").decode("ascii")
        self.archive.write_text(json.dumps(doc))
        target = self.root / "recovered.nqdraft.json"
        with self.assertRaises(ReviewError):
            restore(self.archive, target)
        self.assertFalse(target.exists())
        with patch("quest_manager_backup.os.link", side_effect=OSError("test failure")):
            with self.assertRaises(ReviewError):
                backup(self.source, self.root / "failure.nqbackup.json")
        self.assertFalse((self.root / "failure.nqbackup.json").exists())
        self.assertFalse(list(self.root.glob(".nqbackup-*.tmp")))

    def test_reject_unrelated_files_and_path_fields(self):
        secret = self.root / "connection.dpapi"
        secret.write_bytes(b"synthetic secret")
        with self.assertRaises(ReviewError):
            backup(secret, self.archive)
        fake = self.root / "unrelated.nqcandidate.lua"
        fake.write_text("return 123")
        with self.assertRaises(ReviewError):
            backup(fake, self.archive)
        backup(self.source, self.archive)
        doc = json.loads(self.archive.read_text())
        doc["path"] = "../outside.lua"
        self.archive.write_text(json.dumps(doc))
        with self.assertRaises(ReviewError):
            inspect(self.archive)
