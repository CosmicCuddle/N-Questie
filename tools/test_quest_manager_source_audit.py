import tempfile
import unittest
from pathlib import Path
from quest_manager_source_audit import read, reconcile, compare_spawn, TOLERANCE, review_lines
from quest_manager_review import ReviewError
from quest_manager_mapdata import OUTDOOR

class SourceAuditTests(unittest.TestCase):
    def test_quantised_candidate_and_ambiguity(self):
        candidate={"areaId":1519,"uiMapID":1453,"questieMapStatus":"candidate only","questiePercentX":20,"questiePercentY":30}
        _,physical,width,height,left,top=OUTDOOR[1519]
        spawn={"raw":{"guid":1,"map":physical,"position_y":left-width*.20,"position_x":top-height*.30},"mapCandidates":[candidate]}
        self.assertEqual(compare_spawn(spawn,[(1519,20+TOLERANCE/2,30),(1519,20.2,30),(12,20,30)]),[0])
        self.assertEqual(compare_spawn(spawn,[(1519,20,30),(1519,20,30)]),[0,1])
        self.assertEqual(compare_spawn(spawn,[(1519,-1,-1)]),[])
        self.assertEqual(compare_spawn({"raw":{"guid":2}},[(1519,20,30)]),[])
        forged=dict(spawn,mapCandidates=[dict(candidate,questiePercentX=40)])
        self.assertEqual(compare_spawn(forged,[(1519,40,30)]),[])
        wrong=dict(spawn,raw=dict(spawn["raw"],map=530))
        self.assertEqual(compare_spawn(wrong,[(1519,20,30)]),[])
    def test_source_discrepancies_not_approved(self):
        rows=[{"id":9,"dependencies":[{"type":"item","id":10},{"type":"npc","id":20,"spawns":[{"raw":{"guid":1}}]}],
               "lootEvidence":[{"item":10,"candidates":[{"owner":{"type":"npc","id":20}}]}]}]
        compiled={("item",10):{"exists":True,"points":[],"drops":[("npcDrops",21),("vendors",22)]},
                  ("npc",20):{"exists":True,"points":[(1519,20,30)],"drops":[]}}
        report=reconcile(rows,compiled);item,npc=report["records"][0]["entities"]
        self.assertEqual(item["serverOnly"],[("npc",20)])
        self.assertEqual(item["clientOnly"],[("npc",21)])
        self.assertEqual(npc["status"],"marker review required")
        self.assertFalse(report["markerApproval"])
        summary="\n".join(review_lines(report,9))
        self.assertIn("World-only loot links: npc 20",summary)
        self.assertIn("Questie-only loot links: npc 21",summary)
        self.assertIn("Other Questie sources (preserved): vendors 22",summary)
        self.assertIn("Existing item loot links are not automatically corrected.",summary)
        self.assertIn("0/1 world spawns match a single compiled point",summary)
        self.assertIn("gameplay remain unverified",summary)
        self.assertEqual(review_lines(report,99),[])

    def test_parse_complete_and_refuse_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.log"
            path.write_text("NQ_MANAGER_SOURCE npc 20 1\nNQ_MANAGER_POINT npc 20 1519 20.000000 30.000000\n")
            self.assertEqual(read(path,{("npc",20)})[("npc",20)]["points"],[(1519,20,30)])
            with self.assertRaises(ReviewError): read(path,{("npc",20),("item",10)})
