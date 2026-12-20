import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch
from quest_manager_correction_review import prepare, save, verify_saved
from quest_manager_correction_stage import inspect, save_report
from quest_manager_master import save as save_master
from quest_manager_editor import Drafts, original, ReviewError
from test_quest_manager_ordinary import fixture
from test_quest_manager_effective_titles import fixture_log

class CorrectionStageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        self.master=root/"master.nqmaster.json";self.log=root/"m0.log";self.proposal=root/"title.nqcorrection.json";self.report=root/"title.nqcorrectioncompile.json"
        row=fixture(2002,"npc");drafts=Drafts();drafts.put(row,dict(original(row),LogTitle="Synthetic replacement"))
        save_master(self.master,[row],drafts);self.log.write_text(fixture_log(row["source"]["LogTitle"]),encoding="utf-8")
        self.review=prepare(self.master,self.log,[2002],reason="Fixture")
        save(self.proposal,self.master,self.log,[2002],mode="title",reason="Fixture",expected=self.review)
    def test_saved_proposal_recomputed_and_tamper_rejected(self):
        self.assertEqual(verify_saved(self.proposal,self.master,self.log)[0],self.review)
        doc=json.loads(self.proposal.read_text());doc["records"][0]["operation"]["replacement"]="Changed"
        self.proposal.write_text(json.dumps(doc))
        with self.assertRaises(ReviewError): verify_saved(self.proposal,self.master,self.log)
    def test_failed_compile_leaves_no_report(self):
        with patch("quest_manager_correction_stage.compile_titles",side_effect=ReviewError("Fixture refusal")):
            with self.assertRaises(ReviewError): save_report(self.report,self.proposal,self.master,self.log,repo="test",confirmed_binding={})
        self.assertFalse(self.report.exists())
