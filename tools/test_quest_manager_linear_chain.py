"""Synthetic linear-chain conversion regressions."""
import copy
import unittest
from quest_manager_chains import attach
from quest_manager_linear_chain import plan
from quest_manager_review import ReviewError
from test_quest_manager_ordinary import fixture

A,B,C=931001,931002,931003

class LinearChainTests(unittest.TestCase):
    def setUp(self):
        self.rows=[fixture(q,"npc") for q in (A,B,C)]
        self.rows[0]["addon"]["NextQuestID"]=B
        self.rows[1]["addon"]["PrevQuestID"]=A
        self.rows[1]["addon"]["NextQuestID"]=C
        self.edges=[(A,"NextQuestID",B),(B,"PrevQuestID",A),(B,"NextQuestID",C)]
        attach(self.rows,[A],self.edges)
    def test_linear_predecessors_and_no_mutation(self):
        original=copy.deepcopy(self.rows)
        self.assertEqual(plan(self.rows,set(),set()),{B:{"preQuestSingle":[A]},C:{"preQuestSingle":[B]}})
        self.assertEqual(self.rows,original)
    def test_unselected_existing_hidden_and_missing_refused(self):
        for rows,existing,hidden in ((self.rows[:2],set(),set()),(self.rows,{B},set()),(self.rows,set(),{C})):
            with self.assertRaises(ReviewError):plan(rows,existing,hidden)
        rows=copy.deepcopy(self.rows);rows[1]["status"]="Unverified"
        with self.assertRaises(ReviewError):plan(rows,set(),set())
    def test_unsupported_rules_refused(self):
        for table,key,value in (("addon","PrevQuestID",-A),("addon","ExclusiveGroup",1),
                                ("addon","SpecialFlags",1),("source","RewardNextQuest",C),("source","Flags",8)):
            rows=copy.deepcopy(self.rows);rows[1][table][key]=value
            with self.subTest(field=key),self.assertRaises(ReviewError):plan(rows,set(),set())
        rows=copy.deepcopy(self.rows);attach(rows,[A],self.edges+[(A,"BreadcrumbForQuestId",C)])
        with self.assertRaises(ReviewError):plan(rows,set(),set())
    def test_incomplete_and_inconsistent_snapshot_refused(self):
        for mutation in ("missing","one-sided","extra","changed"):
            rows=copy.deepcopy(self.rows)
            if mutation=="missing":rows[0].pop("chainEvidence")
            elif mutation=="one-sided":rows[0]["chainEvidence"]["links"].pop()
            elif mutation=="extra":rows[0]["chainEvidence"]["links"].append(copy.deepcopy(rows[0]["chainEvidence"]["links"][0]))
            else:rows[1]["addon"]["NextQuestID"]=0
            with self.subTest(mutation=mutation),self.assertRaises(ReviewError):plan(rows,set(),set())
    def test_alternative_and_cycle_refused(self):
        rows=copy.deepcopy(self.rows);rows[2]["addon"]["PrevQuestID"]=A
        attach(rows,[A],self.edges+[(C,"PrevQuestID",A)])
        with self.assertRaises(ReviewError):plan(rows,set(),set())
        rows=copy.deepcopy(self.rows);rows[2]["addon"]["NextQuestID"]=A
        attach(rows,[A],self.edges+[(C,"NextQuestID",A)])
        with self.assertRaises(ReviewError):plan(rows,set(),set())
class IntegratedLinearChainTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from test_quest_manager_effective_titles import fixture_log
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.log=self.root/"index.log"
        self.log.write_text(fixture_log(),encoding="utf-8")
        self.rows=[fixture(q,k) for q,k in zip((920301,920302,920303),("npc","item","gameobject"))]
        self.rows[0]["addon"]["NextQuestID"]=920302
        self.rows[1]["addon"]["NextQuestID"]=920303
        attach(self.rows,[920301],[(920301,"NextQuestID",920302),(920302,"NextQuestID",920303)])

    def test_batch_generation_and_guided_atomicity(self):
        from quest_manager_editor import Drafts
        from quest_manager_ordinary import convert, generate
        from quest_manager_stage import classify_guided
        with self.assertRaises(ReviewError):convert(self.rows[0])
        lua,report=generate(self.rows,Drafts(),self.log)
        self.assertIn("preQuestSingle = {920301}",lua)
        self.assertIn("preQuestSingle = {920302}",lua)
        self.assertNotIn("nextQuestInChain",lua)
        self.assertFalse(report["generationApproved"])
        eligible,outcomes=classify_guided(self.rows,{},set())
        self.assertEqual(eligible,self.rows)
        self.assertEqual([r["status"] for r in outcomes],["New quest"]*3)
        incomplete=self.rows[:2]+[fixture(920304,"npc")]
        eligible,outcomes=classify_guided(incomplete,{},set())
        self.assertEqual([r["id"] for r in eligible],[920304])
        self.assertEqual([r["status"] for r in outcomes],["Needs review","Needs review","New quest"])
        with self.assertRaises(ReviewError):generate(incomplete,Drafts(),self.log)
        eligible,outcomes=classify_guided(self.rows,{920302:"Inherited"},set())
        self.assertEqual(eligible,[])
        self.assertEqual([r["status"] for r in outcomes],["Needs review","Existing quest","Needs review"])

    def test_independent_chain_not_blocked_by_unsupported_chain(self):
        from quest_manager_editor import Drafts
        from quest_manager_ordinary import generate, linked_components
        from quest_manager_stage import classify_guided
        other=[fixture(q,"npc") for q in (931101,931102)]
        other[0]["addon"]["NextQuestID"]=931102
        other[1]["addon"]["PrevQuestID"]=-931101
        attach(other,[931101],[(931101,"NextQuestID",931102),(931102,"PrevQuestID",-931101)])
        records=self.rows+other+[fixture(931103,"npc")]
        self.assertEqual([[r["id"] for r in c] for c in linked_components(records)],
                         [[920301,920302,920303],[931101,931102]])
        eligible,outcomes=classify_guided(records,{},set())
        self.assertEqual([r["id"] for r in eligible],[920301,920302,920303,931103])
        self.assertEqual([r["status"] for r in outcomes],["New quest"]*3+["Needs review"]*2+["New quest"])
        lua,_=generate(eligible,Drafts(),self.log)
        self.assertIn("preQuestSingle = {920301}",lua)
        self.assertNotIn("[931101]",lua)
        self.assertNotIn("[931102]",lua)
        # An unsupported incoming edge to the otherwise supported chain
        # must join the components and prevent a partial import.
        other[0]["addon"]["NextQuestID"]=920301
        attach(records,[920301,931101],[(920301,"NextQuestID",920302),(920302,"NextQuestID",920303),
                                       (931101,"NextQuestID",920301),(931102,"PrevQuestID",-931101)])
        eligible,outcomes=classify_guided(records,{},set())
        self.assertEqual([r["id"] for r in eligible],[931103])

    def test_actual_loader_compiler(self):
        import shutil
        import subprocess
        from quest_manager_ordinary import save
        from quest_manager_editor import Drafts
        if not shutil.which("lua5.1"):self.skipTest("Lua 5.1 available in Linux overlay CI")
        target=self.root/"chain.nqordinary.lua"
        save(target,self.rows,Drafts(),self.log)
        subprocess.run(["lua5.1","tests/compat/nq_manager_ordinary_compiled.lua",str(target),"linear-chain"],check=True,timeout=30)

if __name__=="__main__":unittest.main()
