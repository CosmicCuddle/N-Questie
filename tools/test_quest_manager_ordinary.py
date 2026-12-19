import tempfile
import unittest
import shutil
import subprocess
from pathlib import Path
from quest_manager_editor import Drafts, ReviewError, original
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS
from quest_manager_ordinary import convert, generate, save
from test_quest_manager_effective_titles import fixture_log

def fixture(qid, kind):
    src = {f:0 for f in QUEST_FIELDS}
    src.update(ID=qid, LogTitle="Synthetic "+kind, LogDescription="Fixture", MinLevel=10, QuestLevel=12, QuestSortID=130)
    addon = {f:0 for f in ADDON_FIELDS}
    addon["ID"] = qid
    def entity(t,i):
        return {"type":t,"id":i,"template":{"entry":i},"spawns":[{"raw":{"guid":i}}] if t!="item" else []}
    row = {"id":qid,"status":"Review required","source":src,"addon":addon,
        "relationships":{"starts":[{"type":"npc","id":7711}],"ends":[{"type":"npc","id":7711}]},
        "dependencies":[entity("npc",7711)],
        "conditionEvidence":{"scope":"direct quest-offer source type 19 only","status":"No direct rows observed","rows":[]}}
    if kind=="npc":
        src.update(RequiredNpcOrGo1=7712,RequiredNpcOrGoCount1=3,RequiredNpcOrGo2=7713,RequiredNpcOrGoCount2=2)
        row["dependencies"] += [entity("npc",7712),entity("npc",7713)]
    elif kind=="gameobject":
        src.update(RequiredNpcOrGo1=-8811,RequiredNpcOrGoCount1=2)
        row["dependencies"].append(entity("gameobject",8811))
        row["relationships"]["ends"] = [{"type":"gameobject","id":8811}]
    else:
        src.update(RequiredItemId1=6611,RequiredItemCount1=5)
        row["dependencies"] += [entity("item",6611),entity("npc",7712)]
        row["lootEvidence"] = [{"item":6611,"candidates":[{"owner":{"type":"npc","id":7712}}]}]
    return row

class OrdinaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.log=self.root/"index.log"
        self.log.write_text(fixture_log(),encoding="utf-8")
        self.rows=[fixture(920301,"npc"),fixture(920302,"item"),fixture(920303,"gameobject")]
    def test_conversion_and_review_only_output(self):
        lua,report=generate(self.rows,Drafts(),self.log)
        self.assertIn("killNpcs = {7712, 7713}",lua)
        self.assertIn("itemObjectives = {6611}",lua)
        self.assertIn("objectObjectives = {8811}",lua)
        self.assertNotIn("RegisterCorrection",lua)
        self.assertEqual(report["records"][0]["objectives"][0]["count"],3)
        self.assertFalse(report["generationApproved"])
        target=self.root/"test.nqordinary.lua"
        save(target,self.rows,Drafts(),self.log)
        with self.assertRaises(ReviewError): save(target,self.rows,Drafts(),self.log)
    def test_refuse_unsupported_and_unobserved(self):
        for key,value in (("Flags",8),("StartItem",9),("RequiredItemId1",6611)):
            row=fixture(920301,"npc");row["source"][key]=value
            with self.assertRaises(ReviewError): convert(row)
        row=fixture(920301,"npc");row["dependencies"][1]["spawns"]=[]
        with self.assertRaises(ReviewError): convert(row)
        row=fixture(920302,"item");row["lootEvidence"]=[]
        with self.assertRaises(ReviewError): convert(row)
        row=fixture(2002,"npc")
        with self.assertRaises(ReviewError): generate([row],Drafts(),self.log)
    def test_absent_hidden_quest_refused(self):
        self.log.write_text(fixture_log(absent=(920301,)),encoding="utf-8")
        with self.assertRaises(ReviewError):
            generate(self.rows,Drafts(),self.log)

    @unittest.skipUnless(shutil.which("lua5.1"),"Lua 5.1 available in Linux overlay CI")
    def test_actual_loader_compiler(self):
        target=self.root/"test.nqordinary.lua"
        save(target,self.rows,Drafts(),self.log)
        subprocess.run(["lua5.1","tests/compat/nq_manager_ordinary_compiled.lua",str(target)],check=True,timeout=30)
