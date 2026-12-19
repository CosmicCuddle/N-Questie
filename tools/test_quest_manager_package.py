import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from quest_manager_editor import Drafts, ReviewError
from quest_manager_package import build, verify, PREFIX, CANDIDATE, REPORT, MANIFEST, ROOTS
from test_quest_manager_ordinary import fixture
from test_quest_manager_effective_titles import fixture_log

class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.base=self.root/"Questie-335";self.base.mkdir()
        (self.base/"Questie-335.toc").write_text("## Interface: 30300\nCompat"+chr(92)+"NQuestieCustomQuestData.lua\nCompat"+chr(92)+"NQuestieCustomQuestLoader.lua\n")
        for name in ("Questie.lua","embeds.xml"): (self.base/name).write_bytes(b"baseline")
        for name in ROOTS:
            (self.base/name).mkdir();(self.base/name/"fixture.lua").write_bytes(b"preserve custom")
        for name in ("NQuestieCustomQuestData.lua","NQuestieCustomQuestLoader.lua"):
            (self.base/"Compat"/name).write_bytes(b"preserve existing loader")
        self.log=self.root/"index.log";self.log.write_text(fixture_log(),encoding="utf-8")
        self.rows=[fixture(920301,"npc"),fixture(920302,"item"),fixture(920303,"gameobject")]
        self.target=self.root/"review.nqreview.zip"
    def create(self): return build(self.base,self.target,self.rows,Drafts(),self.log)
    def test_exact_baseline_and_inactive_review(self):
        before={p.relative_to(self.base).as_posix():p.read_bytes() for p in self.base.rglob("*") if p.is_file()}
        result=self.create()
        self.assertEqual(result["baselineFiles"],len(before))
        self.assertFalse(result["generationApproved"])
        self.assertEqual(verify(self.target),result)
        with zipfile.ZipFile(self.target) as z:
            for name,data in before.items(): self.assertEqual(z.read(PREFIX+name),data)
            self.assertIn(b"killNpcs",z.read(CANDIDATE))
            self.assertFalse(json.loads(z.read(REPORT))["generationApproved"])
            self.assertNotIn(b"nqordinary",z.read(PREFIX+"Questie-335.toc"))
        with self.assertRaises(ReviewError): self.create()
        self.assertEqual(before,{p.relative_to(self.base).as_posix():p.read_bytes() for p in self.base.rglob("*") if p.is_file()})
    def test_corruption_and_unknown_members(self):
        self.create()
        with zipfile.ZipFile(self.target) as z: members={n:z.read(n) for n in z.namelist()}
        for changed in (dict(members,**{CANDIDATE:b"modified"}),dict(members,**{"../outside.lua":b"x"})):
            with zipfile.ZipFile(self.target,"w") as z:
                for name,data in changed.items(): z.writestr(name,data)
            with self.assertRaises(ReviewError): verify(self.target)
    def test_unexpected_baseline_and_failed_publication(self):
        (self.base/"private.sql").write_bytes(b"synthetic private data")
        with self.assertRaises(ReviewError): self.create()
        self.assertFalse(self.target.exists())
        (self.base/"private.sql").unlink()
        from unittest.mock import patch
        with patch("quest_manager_package.os.link",side_effect=OSError("fixture")):
            with self.assertRaises(ReviewError): self.create()
        self.assertFalse(self.target.exists())
        self.assertFalse(list(self.root.glob(".nqreview-*.tmp")))
