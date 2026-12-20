"""Regression coverage for the bounded missing-gameobject source adapter."""
import copy
import tempfile
import unittest
from pathlib import Path

from quest_manager_coordinates import attach
from quest_manager_mapdata import OUTDOOR
from quest_manager_object_provision import prepare,generate,expected_points
from quest_manager_review import ReviewError
from test_quest_manager_coordinates import fixture

OBJECT=920311
QUEST=920303

class MissingObjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        _,physical,width,height,left,top=OUTDOOR[1519]
        dbc=Path(self.tmp.name)/"WorldMapArea.dbc"
        dbc.write_bytes(fixture([(1,physical,1519,0,left,left-width,top,top-height,-1,0,0)]))
        self.entity={"type":"gameobject","id":OBJECT,"template":{"entry":OBJECT,"name":"Synthetic missing object","type":10},
                     "spawns":[{"raw":{"guid":OBJECT,"id":OBJECT,"map":physical,"zoneId":1519,"areaId":1519,
                                       "phaseMask":1,"spawnMask":1,"position_x":top-height*.40,"position_y":left-width*.60,"position_z":15},
                                "coordinateStatus":"unconverted","availability":"unverified"}]}
        self.row={"id":QUEST,"status":"Review required","dependencies":[self.entity],"issues":[]}
        attach([self.row],dbc)
        self.rows={QUEST:{"objectObjectives":[OBJECT],"finishedByGameObjects":[OBJECT]}}
        self.compiled={("gameobject",OBJECT):{"exists":False,"points":[],"drops":[]}}

    def test_verified_static_source_and_no_existing_overwrite(self):
        plans=prepare([self.row],self.rows,self.compiled)
        self.assertEqual(len(plans),1)
        self.assertEqual(plans[0]["id"],OBJECT)
        self.assertEqual(plans[0]["zoneID"],1519)
        self.assertEqual(plans[0]["name"],"Synthetic missing object")
        self.assertEqual(len(expected_points(plans[0])),1)
        emitted=generate(plans)
        self.assertIn("custom.sources.objects[920311]==nil",emitted)
        self.assertIn("Synthetic missing object",emitted)
        self.compiled["gameobject",OBJECT]["exists"]=True
        self.assertEqual(prepare([self.row],self.rows,self.compiled),[])

    def test_ambiguous_or_unconverted_or_phased_source_refused(self):
        for key,value in (("phaseMask",2),("spawnMask",3),("id",OBJECT+1)):
            row=copy.deepcopy(self.row)
            row["dependencies"][0]["spawns"][0]["raw"][key]=value
            with self.subTest(key=key),self.assertRaises(ReviewError):
                prepare([row],self.rows,self.compiled)
        row=copy.deepcopy(self.row)
        row["dependencies"][0]["spawns"][0]["coordinateStatus"]="unconverted"
        with self.assertRaises(ReviewError):prepare([row],self.rows,self.compiled)

    def test_missing_map_or_name_or_spawn_refused(self):
        for key in ("name","spawns","map"):
            row=copy.deepcopy(self.row)
            if key=="name":row["dependencies"][0]["template"].pop("name")
            elif key=="spawns":row["dependencies"][0]["spawns"]=[]
            else:row.pop("mapEvidence")
            with self.subTest(key=key),self.assertRaises(ReviewError):
                prepare([row],self.rows,self.compiled)

    def test_shared_source_conflict_and_indirect_reference_refused(self):
        second=copy.deepcopy(self.row);second["id"]=QUEST+1
        second["dependencies"][0]["template"]["name"]="Different source"
        rows={**self.rows,QUEST+1:self.rows[QUEST]}
        with self.assertRaises(ReviewError):prepare([self.row,second],rows,self.compiled)
        with self.assertRaises(ReviewError):prepare([self.row],{QUEST:{}},self.compiled)

if __name__=="__main__":unittest.main()
