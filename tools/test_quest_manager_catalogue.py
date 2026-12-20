import tempfile
import unittest
from pathlib import Path
from quest_manager_catalogue import scan
from quest_manager_master import save
from quest_manager_editor import Drafts
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS, ReviewError
from test_quest_manager_ordinary import fixture
from test_quest_manager_effective_titles import fixture_log

class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.master=root/"master.nqmaster.json";self.log=root/"m0.log"
        self.rows=[fixture(920301,"npc"),fixture(920302,"item")]
        save(self.master,self.rows,Drafts());self.log.write_text(fixture_log(absent=(920305,)),encoding="utf-8")
    def test_new_changed_missing_and_protected(self):
        old=self.rows[0]["source"];changed=dict(old,LogTitle="Changed")
        new=dict(old,ID=920303,LogTitle="New")
        hidden=dict(old,ID=920305);existing=dict(old,ID=2002)
        page=sorted([changed,new,hidden,existing],key=lambda r:int(r["ID"]))
        def query(sql,params):
            if "quest_template_addon" in sql: return [self.rows[0]["addon"]]
            return [r for r in page if int(r["ID"])>params[0]]
        report=scan(query,self.master,self.log)
        self.assertEqual(report["counts"],{"reviewedUnchanged":0,"compiledUnreviewed":1,"protected":1,"newCandidates":1,"changed":1,"missing":1})
        self.assertEqual(report["records"][0]["fields"],["quest_template.LogTitle"])
        self.assertFalse(report["records"][1]["selectable"])
        self.assertFalse(report["generationApproved"])
    def test_multiple_pages_and_addon_change(self):
        from unittest.mock import patch
        rows=[self.rows[0]["source"],self.rows[1]["source"]]
        def query(sql,params):
            if "quest_template_addon" in sql:
                return [dict(self.rows[0]["addon"],NextQuestID=5)] if params==(920301,) else [self.rows[1]["addon"]]
            return [r for r in rows if int(r["ID"])>params[0]][:1]
        with patch("quest_manager_catalogue.PAGE",1):
            report=scan(query,self.master,self.log)
        self.assertEqual(report["counts"]["reviewedUnchanged"],1)
        self.assertEqual(report["records"][0]["fields"],["quest_template_addon.NextQuestID"])
    def test_nonincreasing_page_refused(self):
        with self.assertRaises(ReviewError): scan(lambda *_:[self.rows[0]["source"],self.rows[0]["source"]],self.master,self.log)
