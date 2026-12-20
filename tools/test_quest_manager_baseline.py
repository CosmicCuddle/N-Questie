"""Offline synthetic manifest pin and inventory tests."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from quest_manager_baseline import FORMAT,MANIFEST,verify
from quest_manager_package import ROOTS,REQUIRED,json_bytes
from quest_manager_test_bundle import DATA,CORRECTION
from quest_manager_review import ReviewError

class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        runtime=sorted(REQUIRED|{DATA,CORRECTION}|{root+"/fixture.lua" for root in ROOTS})
        files={}
        for name in runtime+["cli/validate-335.lua"]:
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(name.encode("ascii"));files[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        self.snapshot={"revision":"a"*40,"runtime":runtime,"files":files}
        self.raw=json_bytes({"format":FORMAT,**self.snapshot})
        (self.root/MANIFEST).write_bytes(self.raw)
        self.pin=hashlib.sha256(self.raw).hexdigest()

    def test_verify_no_git(self):
        with patch("quest_manager_stage.git",side_effect=AssertionError("unexpected Git")):
            self.assertEqual(verify(self.root,self.pin),self.snapshot)

    def test_missing_or_changed_runtime(self):
        path=self.root/DATA;path.write_bytes(b"changed")
        with self.assertRaises(ReviewError):verify(self.root,self.pin)
        path.unlink()
        with self.assertRaises(ReviewError):verify(self.root,self.pin)

    def test_extra_validator_refused(self):
        (self.root/"cli"/"extra.lua").write_bytes(b"not trusted")
        with self.assertRaises(ReviewError):verify(self.root,self.pin)

    def test_manifest_replacement_not_trusted(self):
        (self.root/MANIFEST).write_bytes(self.raw+b" ")
        with self.assertRaises(ReviewError):verify(self.root,self.pin)
        with self.assertRaises(ReviewError):verify(self.root,None)

if __name__=="__main__":unittest.main()
