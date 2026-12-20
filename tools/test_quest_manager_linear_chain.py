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
if __name__=="__main__":unittest.main()
