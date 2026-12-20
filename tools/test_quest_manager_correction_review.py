import tempfile
import unittest
from pathlib import Path
from quest_manager_correction_review import prepare,save
from quest_manager_master import save as save_master
from quest_manager_editor import Drafts, original, ReviewError
from test_quest_manager_ordinary import fixture
from test_quest_manager_effective_titles import fixture_log

class CorrectionReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.master=root/"master.nqmaster.json";self.evidence=root/"m0.log";self.output=root/"review.nqcorrection.json"
        self.row=fixture(2002,"npc");self.title=self.row["source"]["LogTitle"]
        self.evidence.write_text(fixture_log(self.title),encoding="utf-8")
    def master_file(self,edit=False):
        drafts=Drafts()
        if edit: drafts.put(self.row,dict(original(self.row),LogTitle="New title"))
        save_master(self.master,[self.row],drafts)
    def test_title_expected_value_and_stale_binding(self):
        self.master_file(True)
        result=prepare(self.master,self.evidence,[2002],reason="Synthetic review")
        self.assertEqual(result["records"][0]["operation"],{"field":"name","expected":self.title,"replacement":"New title"})
        self.assertFalse(result["generationApproved"])
        save(self.output,self.master,self.evidence,[2002],mode="title",reason="Synthetic review",expected=result)
        self.evidence.write_text(fixture_log("Changed source"),encoding="utf-8")
        with self.assertRaises(ReviewError): prepare(self.master,self.evidence,[2002],reason="Synthetic review")
    def test_exclusion_is_only_proposal_and_hidden_refused(self):
        self.master_file()
        report=prepare(self.master,self.evidence,[2002],mode="exclusion",reason="Synthetic exclusion")
        self.assertEqual(report["records"][0]["operation"]["replacement"],"proposed exclusion")
        self.assertFalse(report["installationApproved"])
        for ids in ([2001],[30000],[2002,2002]):
            with self.assertRaises(ReviewError): prepare(self.master,self.evidence,ids,mode="exclusion",reason="Fixture")
        self.evidence.write_text(fixture_log(self.title,hidden=True),encoding="utf-8")
        with self.assertRaises(ReviewError): prepare(self.master,self.evidence,[2002],mode="exclusion",reason="Fixture")
    def test_mixed_edit_and_empty_reason_refused(self):
        self.master_file(True)
        with self.assertRaises(ReviewError): prepare(self.master,self.evidence,[2002],mode="exclusion",reason="Fixture")
        with self.assertRaises(ReviewError): prepare(self.master,self.evidence,[2002],reason="")
