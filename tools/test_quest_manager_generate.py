import copy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from quest_manager_editor import Drafts, original, ReviewError
from quest_manager_generate import generate, save, lua_title
from test_quest_manager_editor import fixture

class CandidateGenerationTests(unittest.TestCase):
    def setUp(self):
        self.row = fixture()
        self.row["id"], self.row["source"]["ID"] = 2002, "2002"
        self.store = Drafts()
        self.store.put(self.row, dict(original(self.row), LogTitle="New title"))

    def test_candidate_no_overwrite_or_source_mutation(self):
        before = copy.deepcopy(self.row)
        code = generate([self.row], self.store)
        self.assertIn("return function(database, keys)", code)
        self.assertNotIn("RegisterCorrection", code)
        self.assertNotIn("RequiredNpcOrGo", code)
        self.assertEqual(self.row, before)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.nqcandidate.lua"
            save(path, [self.row], self.store)
            self.assertEqual(path.read_text(), code)
            with self.assertRaises(ReviewError):
                save(path, [self.row], self.store)
            self.assertEqual(path.read_text(), code)
            with self.assertRaises(ReviewError):
                save(Path(tmp) / "NQuestieCustomQuestData.lua", [self.row], self.store)

    def test_block_unsupported_changes_and_reserved(self):
        for edit in (dict(LogDescription="Other text"),
                     dict(RequiredNpcOrGoCount1=8), dict(LogTitle="x"*256),
                     dict(LogTitle="x"+chr(10)+"y")):
            self.store.put(self.row, dict(original(self.row), **edit))
            with self.assertRaises(ReviewError):
                generate([self.row], self.store)
        for qid in (2001, 9685, 109681, 109684):
            row = copy.deepcopy(self.row)
            row["id"], row["source"]["ID"] = qid, str(qid)
            store = Drafts()
            store.put(row, dict(original(row), LogTitle="New title"))
            with self.assertRaises(ReviewError):
                generate([row], store)
        with self.assertRaises(ReviewError):
            lua_title("é"*128)

    @unittest.skipUnless(shutil.which("lua5.1"), "Lua 5.1 required")
    def test_actual_lua_candidate_guard(self):
        row2 = copy.deepcopy(self.row)
        row2["id"], row2["source"]["ID"] = 2003, "2003"
        name = "Quoted "+chr(34)+" "+chr(92)+" café 123"
        self.store.put(row2, dict(original(row2), LogTitle=name))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.nqcandidate.lua"
            save(path, [self.row, row2], self.store)
            harness = Path(tmp) / "test.lua"
            expected = lua_title(original(self.row)["LogTitle"])
            harness.write_text(chr(10).join([
                "local callback = assert(loadfile(arg[1]))()",
                "local db = {[2002]={"+expected+",17}, [2003]={"+expected+",33}}",
                "local keys = {name=1}",
                "local updates = assert(callback(db, keys))",
                "assert(updates[2002][1] == 'New title' and updates[2003][1] == "+lua_title(name)+")",
                "assert(updates[2002][2] == nil and db[2002][1] == "+expected+" and db[2002][2] == 17)",
                "db[2003][1] = 'different'",
                "assert(callback(db, keys) == nil)",
                "assert(callback(db, {name=2}) == nil)",
                "assert(db[2002][1] == "+expected+")",
                "print('NQ_MANAGER_LUA_CANDIDATE_PASS')"]), encoding="ascii")
            result = subprocess.run(["lua5.1", str(harness), str(path)],
                                    check=True, capture_output=True, text=True, timeout=15)
            self.assertIn("NQ_MANAGER_LUA_CANDIDATE_PASS", result.stdout)
