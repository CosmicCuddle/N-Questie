import json
import tempfile
import unittest
from pathlib import Path
from quest_manager_addon_backup import create, restore, MANIFEST, ReviewError

class SavedVariablesBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "SavedVariables"
        self.source.mkdir()
        (self.source / "Questie-335.lua").write_bytes(b"QuestieConfig = {}")
        (self.source / "Questie-335.lua.bak").write_bytes(b"previous config")
        (self.source / "OtherAddon.lua").write_bytes(b"unrelated private data")
        self.backup = self.root / "backup"
        self.target = self.root / "recovery"

    def test_selected_files_only_and_exact_recovery(self):
        self.assertEqual(create(self.source, self.backup, savedvariables=True), 2)
        self.assertEqual(restore(self.backup, self.target, savedvariables=True), 2)
        self.assertEqual(sorted(p.name for p in self.target.iterdir()),
                         ["Questie-335.lua", "Questie-335.lua.bak"])
        for p in self.target.iterdir():
            self.assertEqual(p.read_bytes(), (self.source / p.name).read_bytes())
        with self.assertRaises(ReviewError):
            restore(self.backup, self.target, savedvariables=True)

    def test_corruption_unexpected_and_cross_format(self):
        create(self.source, self.backup, savedvariables=True)
        with self.assertRaises(ReviewError):
            restore(self.backup, self.target)
        p = self.backup / "savedvariables" / "Questie-335.lua"
        original = p.read_bytes()
        p.write_bytes(b"x"*len(original))
        with self.assertRaises(ReviewError):
            restore(self.backup, self.target, savedvariables=True)
        self.assertFalse(self.target.exists())
        p.write_bytes(original)
        (p.parent / "OtherAddon.lua").write_bytes(b"x")
        with self.assertRaises(ReviewError):
            restore(self.backup, self.target, savedvariables=True)
        self.assertFalse(self.target.exists())

    def test_missing_main_and_live_destination(self):
        (self.source / "Questie-335.lua").unlink()
        with self.assertRaises(ReviewError):
            create(self.source, self.backup, savedvariables=True)
        self.assertFalse(self.backup.exists())
        (self.source / "Questie-335.lua").write_bytes(b"QuestieConfigCharacter = {}")
        create(self.source, self.backup, savedvariables=True)
        wtf = self.root / "WTF"
        wtf.mkdir()
        with self.assertRaises(ReviewError):
            restore(self.backup, wtf / "new", savedvariables=True)
