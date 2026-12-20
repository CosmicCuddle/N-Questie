import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from quest_manager_test_bundle import build,verify,recover,STAGED,ROLLBACK,DATA,REPORT,CORRECTION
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

    def test_recover_both_copies_and_refuse_overwrite(self):
        self.publish()
        before=self.target.read_bytes()
        for staged,source in ((False,self.old),(True,self.new)):
            folder=self.root/("staged-recovery" if staged else "rollback-recovery")
            recover(self.target,folder,staged=staged)
            for name in self.expected:
                self.assertEqual((folder/"Questie-335"/name).read_bytes(),(source/name).read_bytes())
            self.assertTrue((folder/"recovery-manifest.json").is_file())
            with self.assertRaises(ReviewError): recover(self.target,folder,staged=staged)
        self.assertEqual(self.target.read_bytes(),before)
    def test_refuse_live_path_and_corrupt_recovery(self):
        self.publish()
        parent=self.root/"AddOns";parent.mkdir()
        with self.assertRaises(ReviewError): recover(self.target,parent/"new")
        self.assertFalse((parent/"new").exists())
        with zipfile.ZipFile(self.target) as z: entries={n:z.read(n) for n in z.namelist()}
        entries[ROLLBACK+DATA]+=b"corrupted"
        with zipfile.ZipFile(self.target,"w") as z:
            for name,data in entries.items(): z.writestr(name,data)
        folder=self.root/"refused"
        with self.assertRaises(ReviewError): recover(self.target,folder)
        self.assertFalse(folder.exists())
    def test_failed_recovery_removes_only_new_folder(self):
        self.publish()
        folder=self.root/"failed"
        with patch("quest_manager_test_bundle.os.fsync",side_effect=OSError("fixture")):
            with self.assertRaises(ReviewError): recover(self.target,folder)
        self.assertFalse(folder.exists())
        self.assertTrue(self.target.is_file())

    def combined(self):
        original=b"-- original correction fixture"
        for folder in (self.old,self.new):
            (folder/CORRECTION).write_bytes(original)
        self.expected[CORRECTION]={"sha256":hash_bytes(original)}
        candidate=original+b"\n-- isolated marker append"
        (self.new/CORRECTION).write_bytes(candidate)
        self.report["baselineRuntimeSha256"]=hash_bytes(json_bytes({n:e["sha256"] for n,e in self.expected.items()}))
        self.report["markerStaging"]={"status":"passed-isolated","selected":[{"kind":"npc","id":197,
            "proposal":{"markerApproval":False,"nativeValidation":"pending","proposedAppend":[{"synthetic":True}],"unresolved":[]}}],
            "stagedCorrectionSha256":hash_bytes(candidate),"nativeValidation":"pending","installationApproved":False}
    def test_combined_bundle_exact_two_files_and_recovery(self):
        self.combined()
        result=self.publish()
        self.assertEqual(result["changedFiles"],sorted([DATA,CORRECTION]))
        self.assertEqual(result,verify(self.target))
        for staged,source in ((False,self.old),(True,self.new)):
            folder=self.root/("combined-staged" if staged else "combined-original")
            recover(self.target,folder,staged=staged)
            for name in self.expected:
                self.assertEqual((folder/"Questie-335"/name).read_bytes(),(source/name).read_bytes())
    def test_combined_refuses_missing_report_or_nonappend(self):
        self.combined()
        marker=self.report.pop("markerStaging")
        with self.assertRaises(ReviewError): self.publish()
        self.assertFalse(self.target.exists())
        self.report["markerStaging"]=marker
        (self.new/CORRECTION).write_bytes(b"replacement")
        marker["stagedCorrectionSha256"]=hash_bytes(b"replacement")
        with self.assertRaises(ReviewError): self.publish()
        self.assertFalse(self.target.exists())
    def test_combined_refuses_duplicate_unresolved_or_approved_marker(self):
        self.combined()
        marker=self.report["markerStaging"];selected=marker["selected"]
        selected.append(selected[0])
        with self.assertRaises(ReviewError): self.publish()
        selected.pop()
        selected[0]["proposal"]["unresolved"]=[{"reason":"unknown"}]
        with self.assertRaises(ReviewError): self.publish()
        selected[0]["proposal"]["unresolved"]=[]
        marker["installationApproved"]=True
        with self.assertRaises(ReviewError): self.publish()
        self.assertFalse(self.target.exists())
