import unittest
from quest_manager_stage import compare, relation_plan, replace_once
from quest_manager_editor import ReviewError

class StageTests(unittest.TestCase):
    def test_reverse_relationship_preservation(self):
        rows={920301:{"name":"Synthetic","requiredLevel":10,"questLevel":12,"requiredRaces":0,"requiredClasses":0,"zoneOrSort":9,
                       "startedByNpcs":[197],"finishedByNpcs":[197],"killNpcs":[6]}}
        plan=relation_plan(rows)
        key=("npc",197,"questStarts");end=("npc",197,"questEnds")
        base=({7:"Old"},{8},{7:("old",)},{7:"010002"},{key:[7],end:[7]},"base")
        fields=("197/-/-","197/-/-","6","-","-","-","-","-","0","0","9","0","-","-","-","0","0","0","0","0")
        staged=({7:"Old",920301:"Synthetic"},{8},{7:("old",),920301:fields},{7:"010002",920301:"0a000c"},
                {key:[7,920301],end:[7,920301]},"stage")
        compare(base,staged,rows,plan)
        bad=list(staged);bad[4]={key:[920301],end:[7,920301]}
        with self.assertRaises(ReviewError): compare(base,bad,rows,plan)
        bad=list(staged);bad[3]={7:"010003",920301:"0a000c"}
        with self.assertRaises(ReviewError): compare(base,bad,rows,plan)
    def test_protected_validator_anchor(self):
        self.assertEqual(replace_once("abc","b","X"),"aXc")
        for text in ("ac","abbc"):
            with self.assertRaises(ReviewError): replace_once(text,"b","X")
