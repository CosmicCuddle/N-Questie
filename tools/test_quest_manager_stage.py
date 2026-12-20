import unittest
from quest_manager_stage import compare, relation_plan, replace_once, save_report, executable
from pathlib import Path
import tempfile
from unittest.mock import patch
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

    def test_save_report_no_overwrite_and_failed_compile(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"report.nqcompile.json"
            with patch("quest_manager_stage.compile_review",side_effect=ReviewError("fixture failure")):
                with self.assertRaises(ReviewError): save_report(path,"r","m","p","e")
            self.assertFalse(path.exists())
            with patch("quest_manager_stage.compile_review",return_value={"installationApproved":False}) as compiler:
                save_report(path,"r","m","p","e",repo="trusted",git_exe="git",lua_exe="lua")
                compiler.assert_called_once_with("r","m","p","e",repo="trusted",git_exe="git",lua_exe="lua")
                with self.assertRaises(ReviewError): save_report(path,"r","m","p","e")
            self.assertIn(b"false",path.read_bytes())
    def test_missing_tool_refused(self):
        with self.assertRaises(ReviewError): executable("lua","relative-missing-tool")
