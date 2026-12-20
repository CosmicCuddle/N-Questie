import tempfile
import unittest
import json
import zipfile
from pathlib import Path
from quest_manager_editor import Drafts, ReviewError, original
from quest_manager_master import save as save_master
from quest_manager_approval import inspect, save, verify_receipt
from quest_manager_package import build, ROOTS, CANDIDATE, REPORT, MANIFEST, hash_bytes, json_bytes
from test_quest_manager_ordinary import fixture
from test_quest_manager_effective_titles import fixture_log

class ApprovalTests(unittest.TestCase):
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
        self.rows=[fixture(920301,"npc"),fixture(920302,"item")]
        self.master=self.root/"master.nqmaster.json"
        self.package=self.root/"review.nqreview.zip"
        self.receipt=self.root/"review.nqapproval.json"
        save_master(self.master,self.rows,Drafts())
        build(self.base,self.package,self.rows,Drafts(),self.log)
    def binding(self): return inspect(self.master,self.package,self.log)
    def test_exact_scope_and_no_overwrite(self):
        binding=self.binding()
        self.assertEqual([r["id"] for r in binding["records"]],[920301,920302])
        self.assertFalse(binding["generationApproved"])
        self.assertFalse(binding["installationApproved"])
        save(self.receipt,self.master,self.package,self.log,confirmed_binding=binding)
        self.assertEqual(verify_receipt(self.receipt,self.master,self.package,self.log),binding)
        with self.assertRaises(ReviewError):
            save(self.receipt,self.master,self.package,self.log,confirmed_binding=binding)
    def test_stale_confirmation_and_changed_evidence(self):
        binding=self.binding()
        with self.assertRaises(ReviewError):
            save(self.receipt,self.master,self.package,self.log,confirmed_binding={})
        self.assertFalse(self.receipt.exists())
        save(self.receipt,self.master,self.package,self.log,confirmed_binding=binding)
        self.log.write_text(fixture_log()+"\n",encoding="utf-8")
        with self.assertRaises(ReviewError): verify_receipt(self.receipt,self.master,self.package,self.log)
    def test_rehashed_candidate_and_proposed_master_refused(self):
        with zipfile.ZipFile(self.package) as z: members={n:z.read(n) for n in z.namelist()}
        before=dict(members)
        members[CANDIDATE]+=b"-- modified"
        doc=json.loads(members[MANIFEST])
        for row in doc["files"]:
            if row["path"]==CANDIDATE:
                row.update(size=len(members[CANDIDATE]),sha256=hash_bytes(members[CANDIDATE]))
        members[MANIFEST]=json_bytes(doc)
        with zipfile.ZipFile(self.package,"w") as z:
            for name,data in members.items(): z.writestr(name,data)
        with self.assertRaises(ReviewError): self.binding()
        with zipfile.ZipFile(self.package,"w") as z:
            for name,data in before.items(): z.writestr(name,data)
        edits=Drafts();edits.put(self.rows[0],dict(original(self.rows[0]),LogTitle="Changed title"))
        other=self.root/"changed.nqmaster.json";save_master(other,self.rows,edits)
        with self.assertRaises(ReviewError): inspect(other,self.package,self.log)
