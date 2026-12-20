import unittest
from quest_manager_marker_candidates import candidate, proposals
from quest_manager_mapdata import OUTDOOR, SOURCE_BLOBS

class MarkerCandidateTests(unittest.TestCase):
    def fixture(self):
        ui,physical,width,height,left,top=OUTDOOR[1519]
        raw={"guid":5,"id1":7,"id2":0,"id3":0,"map":physical,"zoneId":1519,"areaId":1519,
             "phaseMask":1,"spawnMask":1,"position_x":top-height*.30,"position_y":left-width*.20,"position_z":15}
        spawn={"raw":raw,"coordinateStatus":"candidate","mapCandidates":[{"areaId":1519,"uiMapID":ui,
                "questieMapStatus":"candidate only","questiePercentX":20,"questiePercentY":30,"mapPercentX":20,"mapPercentY":30}]}
        row={"mapEvidence":{"source":"Local WorldMapArea.dbc","sha256":"a"*64,"questieMapSourceBlobs":SOURCE_BLOBS}}
        entity={"type":"npc","id":7,"spawns":[spawn]}
        return row,entity,spawn
    def test_append_and_preserve_existing(self):
        row,entity,spawn=self.fixture();old=[(1519,50,60)]
        result=proposals(row,entity,{"exists":True,"points":old})
        self.assertEqual(len(result["proposedAppend"]),1)
        self.assertEqual(result["expectedOldPoints"],[[1519,50,60]])
        self.assertEqual(old,[(1519,50,60)])
        self.assertFalse(result["markerApproval"])
        self.assertEqual(proposals(row,entity,{"exists":True,"points":[(1519,20,30)]})["proposedAppend"],[])
        self.assertEqual(proposals(row,entity,{"exists":False,"points":[]})["proposedAppend"],[])
    def test_refuse_unknown_conflicting_phased_and_alternate(self):
        for key,value in (("zoneId",0),("areaId",12),("phaseMask",2),("id2",8),("map",530)):
            row,entity,spawn=self.fixture();spawn["raw"][key]=value
            self.assertIsNone(candidate(row,entity,spawn)[0])
        row,entity,spawn=self.fixture();spawn["mapCandidates"][0]["mapPercentX"]=80
        self.assertIsNone(candidate(row,entity,spawn)[0])
    def test_gameobject_and_duplicate_codec(self):
        row,entity,spawn=self.fixture();entity["type"]="gameobject";spawn["raw"]["id"]=7
        entity["spawns"].append(dict(spawn,raw=dict(spawn["raw"],guid=6)))
        result=proposals(row,entity,{"exists":True,"points":[]})
        self.assertEqual(len(result["proposedAppend"]),1)
        self.assertEqual(len(result["unresolved"]),1)
