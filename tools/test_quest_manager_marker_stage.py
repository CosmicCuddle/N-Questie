import unittest
import shutil
import subprocess
import tempfile
from pathlib import Path
from quest_manager_marker_stage import codec,generate,expected_points
from quest_manager_review import ReviewError

class MarkerStageTests(unittest.TestCase):
    def test_codec_sentinel_and_duplicate_guard(self):
        self.assertEqual(codec((1519,-1,-1)),(1519,0,0))
        self.assertEqual(codec((1519,round(818/40.90,6),round(1227/40.90,6))),(1519,818,1227))
        with self.assertRaises(ReviewError): codec((1519,20.123,30.123))
        plan={"kind":"npc","id":197,"old":[(1519,818,1227)],"append":[(1519,818,1227)]}
        with self.assertRaises(ReviewError): generate([plan],"npc")
    @unittest.skipUnless(shutil.which("lua5.1"),"Lua 5.1 required")
    def test_lua_guard_preserves_raw_old_and_refuses_mismatch(self):
        plan={"kind":"npc","id":197,"old":[(1519,818,1227)],"append":[(1519,1636,2045)]}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);candidate=root/"candidate.lua";candidate.write_text(generate([plan],"npc"),encoding="ascii")
            harness=root/"test.lua"
            harness.write_text(chr(10).join(["local cb=assert(loadfile(arg[1]))()",
                "local x,y=(818+0.1)/40.90,(1227+0.1)/40.90",
                "local db={[197]={[7]={[1519]={{x,y}}},[1]='old'}}",
                "local update=assert(cb(db,{spawns=7}))",
                "assert(#db[197][7][1519]==1 and #update[197][7][1519]==2)",
                "assert(update[197][7][1519][1][1]==x and update[197][7][1519][1][2]==y)",
                "assert(update[197][1]==nil and db[197][1]=='old')",
                "db[197][7][1519][1][1]=90;assert(cb(db,{spawns=7})==nil)",
                "assert(cb(db,{spawns=4})==nil)"]),encoding="ascii")
            subprocess.run(["lua5.1",str(harness),str(candidate)],check=True,timeout=15)
