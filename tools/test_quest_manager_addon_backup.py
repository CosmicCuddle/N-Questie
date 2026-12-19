import json
import tempfile
import unittest
from pathlib import Path
from quest_manager_addon_backup import create, restore, MANIFEST, ReviewError

class AddonBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "Questie-335"
        self.source.mkdir()
        for name in ("Questie-335.toc", "Questie.lua", "embeds.xml"):
            (self.source / name).write_bytes(b"synthetic")
        (self.source / "Compat").mkdir()
        (self.source / "Compat" / "Custom.lua").write_bytes(b"custom data")
        self.backup = self.root / "backup"
        self.recovered = self.root / "recovered"

    def test_full_tree_roundtrip_and_no_overwrite(self):
        self.assertEqual(create(self.source, self.backup), 4)
        self.assertEqual(restore(self.backup, self.recovered), 4)
        for p in self.source.rglob("*"):
            if p.is_file():
                self.assertEqual(p.read_bytes(), (self.recovered / p.relative_to(self.source)).read_bytes())
        with self.assertRaises(ReviewError):
            restore(self.backup, self.recovered)
        with self.assertRaises(ReviewError):
            create(self.source, self.backup)

    def test_corruption_and_unexpected_files(self):
        create(self.source, self.backup)
        p = self.backup / "addon" / "Compat" / "Custom.lua"
        p.write_bytes(b"wrong bytes")
        with self.assertRaises(ReviewError):
            restore(self.backup, self.recovered)
        self.assertFalse(self.recovered.exists())
        p.write_bytes(b"custom data")
        (self.backup / "addon" / "unexpected.lua").write_bytes(b"x")
        with self.assertRaises(ReviewError):
            restore(self.backup, self.recovered)
        self.assertFalse(self.recovered.exists())

    def test_path_escape_and_live_destination(self):
        create(self.source, self.backup)
        p = self.backup / MANIFEST
        data = json.loads(p.read_text())
        data["files"][0]["path"] = "../outside.lua"
        p.write_text(json.dumps(data))
        with self.assertRaises(ReviewError):
            restore(self.backup, self.recovered)
        self.assertFalse(self.recovered.exists())
        addons = self.root / "AddOns"
        addons.mkdir()
        with self.assertRaises(ReviewError):
            create(self.source, addons / "new")
        with self.assertRaises(ReviewError):
            create(self.source, self.source / "nested")
