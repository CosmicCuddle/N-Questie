"""Synthetic resource integrity checks for the self-contained application."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import quest_manager_bundled as bundled
from quest_manager_baseline import FORMAT,MANIFEST
from quest_manager_package import ROOTS,REQUIRED,json_bytes
from quest_manager_test_bundle import DATA,CORRECTION
from quest_manager_review import ReviewError

class BundledTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve()
        self.root=self.base/bundled.DIRECTORY
        self.baseline=self.root/"baseline"
        self.compiler=self.root/"compiler"
        self.baseline.mkdir(parents=True);self.compiler.mkdir()
        self.lua=self.compiler/"lua.exe";self.lua.write_bytes(b"synthetic executable")
        runtime=sorted(REQUIRED|{DATA,CORRECTION}|{p+"/fixture.lua" for p in ROOTS})
        files={}
        for name in runtime+["cli/validate-335.lua"]:
            path=self.baseline/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(name.encode("ascii"));files[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        raw=json_bytes({"format":FORMAT,"revision":"a"*40,"runtime":runtime,"files":files})
        (self.baseline/MANIFEST).write_bytes(raw)
        self.pins={"format":bundled.FORMAT,"baselineSha256":hashlib.sha256(raw).hexdigest(),
                   "compilerSha256":hashlib.sha256(self.lua.read_bytes()).hexdigest()}
        (self.root/bundled.PINS).write_text(json.dumps(self.pins),encoding="ascii")

    def test_frozen_resources_are_preferred_without_git(self):
        with patch("quest_manager_bundled.sys.frozen",True,create=True),patch("quest_manager_bundled.sys._MEIPASS",str(self.base),create=True),patch("quest_manager_stage.git",side_effect=AssertionError("unexpected Git")):
            identity=bundled.locate()
            self.assertEqual(identity["checkout"],str(self.baseline))
            self.assertEqual(identity["lua"],str(self.lua))
            self.assertEqual(identity["baselineSha256"],self.pins["baselineSha256"])
            bundled.recheck(identity)

    def test_unfrozen_application_does_not_auto_trust_adjacent_resources(self):
        with patch("quest_manager_bundled.sys.frozen",False,create=True),patch("quest_manager_bundled.sys._MEIPASS",str(self.base),create=True):
            self.assertIsNone(bundled.locate())

    def test_modified_compiler_refused_without_execution(self):
        self.lua.write_bytes(b"modified executable")
        with self.assertRaises(ReviewError):bundled.verify_resources(self.root)

    def test_changed_baseline_refused(self):
        (self.baseline/DATA).write_bytes(b"modified addon")
        with self.assertRaises(ReviewError):bundled.verify_resources(self.root)

    def test_invalid_present_resources_do_not_fall_back(self):
        (self.root/bundled.PINS).unlink()
        with patch("quest_manager_bundled.sys.frozen",True,create=True),patch("quest_manager_bundled.sys._MEIPASS",str(self.base),create=True):
            with self.assertRaises(ReviewError):bundled.locate()

if __name__=="__main__":unittest.main()
