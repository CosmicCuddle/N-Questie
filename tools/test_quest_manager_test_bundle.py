import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from quest_manager_test_bundle import build,verify,STAGED,ROLLBACK,DATA,REPORT
from quest_manager_package import ROOTS,REQUIRED,hash_bytes,json_bytes
from quest_manager_review import ReviewError

class TestBundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.old=self.root/"old";self.new=self.root/"new"
        self.old.mkdir();self.new.mkdir()
        self.expected={}
        for name in sorted(REQUIRED|{r+"/fixture.lua" for r in ROOTS}|{DATA}):
            content=b"original "+name.encode("ascii")
            self.expected[name]={"sha256":hash_bytes(content)}
            for folder in (self.old,self.new):
                path=folder/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
        path=self.new/DATA;path.write_bytes(path.read_bytes()+b"\n-- staged fixture")
        self.report={"format":"naxx-quest-compile-report-v1","compilerValidation":"passed-isolated","generationApproved":False,
                     "installationApproved":False,"nativeValidation":"pending","stagedCustomDataSha256":hash_bytes(path.read_bytes()),
                     "baselineRuntimeSha256":hash_bytes(json_bytes({n:e["sha256"] for n,e in self.expected.items()}))}
        self.target=self.root/"test.nqtest.zip"
    def publish(self): return build(self.target,self.new,self.old,self.expected,self.report)
    def test_exact_pair_and_no_overwrite(self):
        self.assertEqual(self.publish(),verify(self.target))
        with zipfile.ZipFile(self.target) as z:
            for name in self.expected:
                self.assertEqual(z.read(ROLLBACK+name),(self.old/name).read_bytes())
                self.assertEqual(z.read(STAGED+name),(self.new/name).read_bytes())
        with self.assertRaises(ReviewError): self.publish()
    def test_changed_baseline_and_publication_failure(self):
        path=self.old/"Questie.lua";before=path.read_bytes();path.write_bytes(b"modified")
        with self.assertRaises(ReviewError): self.publish()
        self.assertFalse(self.target.exists());path.write_bytes(before)
        with patch("quest_manager_test_bundle.os.link",side_effect=OSError("fixture")):
            with self.assertRaises(ReviewError): self.publish()
        self.assertFalse(self.target.exists());self.assertFalse(list(self.root.glob(".nqtest-*.tmp")))
    def test_corrupt_zip_refused(self):
        self.publish()
        with zipfile.ZipFile(self.target) as z: entries={n:z.read(n) for n in z.namelist()}
        entries[STAGED+DATA]+=b"modified"
        with zipfile.ZipFile(self.target,"w") as z:
            for name,data in entries.items(): z.writestr(name,data)
        with self.assertRaises(ReviewError): verify(self.target)
