import tempfile
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path

from quest_manager_snapshot_sources import reader, lookup_spec
from quest_manager_dependencies import collect, NPC_FIELDS, ITEM_FIELDS, SPAWN_FIELDS
from quest_manager_conditions import collect_conditions, FIELDS as CONDITION_FIELDS
from quest_manager_loot import FIELDS as LOOT_FIELDS
from quest_manager_review import ReviewError, QUEST_FIELDS, ADDON_FIELDS
from quest_manager_chains import review_snapshot
from test_quest_manager_dependencies import record

def section(table,fields,rows):
    def value(v):
        return chr(39)+v+chr(39) if isinstance(v,str) else str(v)
    columns=",".join(chr(96)+key+chr(96) for key in fields)
    tuples=[ "("+",".join(value(row.get(key,0)) for key in fields)+")" for row in rows ]
    return "INSERT INTO "+chr(96)+table+chr(96)+" ("+columns+") VALUES\n"+",\n".join(tuples)+";\n"

class OfflineSourceTests(unittest.TestCase):
    def test_collect_real_internal_zip(self):
        # Fixture remains inside a disposable test directory.
        loot=dict(Entry=12,Item=7,Chance=20,MinCount=1,MaxCount=1)
        source=section("creature_loot_template",LOOT_FIELDS,[loot])
        for table in ("gameobject_loot_template","reference_loot_template"):
            source+=section(table,LOOT_FIELDS,[dict(loot,Entry=88,Item=99)])
        source+=section("creature_template",NPC_FIELDS,[dict(entry=7,name="NPC",lootid=12,minlevel=10,maxlevel=12,faction=35)])
        source+=section("gameobject_template",("entry","name","type","Data1"),[dict(entry=7,name="Object",type=3,Data1=13)])
        source+=section("item_template",ITEM_FIELDS,[dict(entry=i,name="Item",startquest=101 if i==9 else 0) for i in (7,8,9)])
        source+=section("creature",SPAWN_FIELDS+("id1","id2","id3"),[dict(guid=1,id1=5,id2=7,position_x=1.5,phaseMask=1,spawnMask=1)])
        source+=section("gameobject",SPAWN_FIELDS+("id",),[dict(guid=1,id=7)])
        source+=section("conditions",CONDITION_FIELDS,[dict(SourceTypeOrReferenceId=19,SourceEntry=101,ConditionTypeOrReference=8,ConditionValue1=66001,ScriptName="")])
        source+=section("quest_template",QUEST_FIELDS,[dict(ID=101,LogTitle="Internal fixture",LogDescription="Test only",StartItem=8,RequiredNpcOrGo1=7,RequiredNpcOrGoCount1=1,RequiredNpcOrGo2=-7,RequiredNpcOrGoCount2=1,RequiredItemId1=7,RequiredItemCount1=1)])
        source+=section("quest_template_addon",ADDON_FIELDS+("BreadcrumbForQuestId",),[dict(ID=101)])
        source+=section("creature_queststarter",("id","quest"),[dict(id=7,quest=101)])
        source+=section("creature_questender",("id","quest"),[dict(id=7,quest=101)])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"internal.zip"
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("internal.sql",source)
            before=path.read_bytes()
            query=reader(path)
            records=collect([record()],query)
            collect_conditions(records,query)
            result=records[0]
            entities={(x["type"],x["id"]):x for x in result["dependencies"]}
            self.assertEqual(set(entities),{("npc",7),("gameobject",7),("item",7),("item",8),("item",9)})
            self.assertEqual(entities["npc",7]["spawns"][0]["raw"]["position_x"],1.5)
            self.assertIn({"type":"item","id":9},result["relationships"]["starts"])
            item=next(x for x in result["lootEvidence"] if x["item"]==7)
            self.assertEqual(item["candidates"][0]["owner"],{"type":"npc","id":7})
            self.assertEqual(result["conditionEvidence"]["rows"][0]["progressionQuestId"],66001)
            combined=review_snapshot([101,66001],path,collect_sources=True)
            self.assertEqual([r["id"] for r in combined],[101,66001])
            self.assertEqual(combined[1]["status"],"Excluded")
            self.assertTrue(combined[0]["chainEvidence"]["seed"])
            self.assertEqual(combined[0]["conditionEvidence"]["rows"][0]["progressionQuestId"],66001)
            self.assertIn({"type":"item","id":9},combined[0]["relationships"]["starts"])
            self.assertEqual({(x["type"],x["id"]) for x in combined[0]["dependencies"]},set(entities))
            from test_quest_manager_coordinates import fixture as dbc_fixture
            dbc=Path(folder)/"WorldMapArea.dbc"
            data=dbc_fixture([(1,0,5,0,100,-100,200,0,-1,0,0)])
            dbc.write_bytes(data)
            mapped=review_snapshot([101,66001],path,collect_sources=True,map_dbc=dbc)
            npc=next(x for x in mapped[0]["dependencies"] if x["type"]=="npc")
            spawn=npc["spawns"][0]
            self.assertEqual(spawn["coordinateStatus"],"candidate")
            self.assertEqual(spawn["availability"],"unverified")
            self.assertEqual(spawn["mapCandidates"][0]["areaId"],5)
            self.assertEqual(mapped[0]["mapEvidence"]["status"],"Candidate area rectangles only")
            self.assertNotIn("mapEvidence",mapped[1])
            self.assertEqual(dbc.read_bytes(),data)
            dbc.write_bytes(b"invalid")
            with self.assertRaisesRegex(ReviewError,"WorldMapArea"):
                review_snapshot([101],path,collect_sources=True,map_dbc=dbc)
            basic=review_snapshot([101],path,discover_chain=False,collect_sources=False,map_dbc=dbc)[0]
            self.assertNotIn("mapEvidence",basic)
            self.assertNotIn("dependencies",basic)
            self.assertNotIn("chainEvidence",basic)
            self.assertEqual(path.read_bytes(),before)
            with self.assertRaisesRegex(ReviewError,"cancelled"):
                reader(path,lambda:True)("SELECT `entry` FROM item_template WHERE (entry IN (%s)) LIMIT 2001",(7,))
    def test_legacy_creature_and_single_index_pass(self):
        from export_world_quests import sql_lines
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"internal.zip"
            source=section("creature",SPAWN_FIELDS+("id",),[dict(guid=1,id=7,position_x=1.5)])
            source+=section("item_template",ITEM_FIELDS,[dict(entry=7,name="Item")])
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("internal.sql",source)
            before=path.read_bytes()
            with patch("quest_manager_snapshot_sources.sql_lines", wraps=sql_lines) as stream:
                query=reader(path)
                rows=query("SELECT `guid`,`id1`,`id2`,`id3` FROM creature WHERE (id1 IN (%s) OR id2 IN (%s) OR id3 IN (%s)) LIMIT 2001",(7,7,7))
                self.assertEqual(rows,[{"guid":1,"id1":7,"id2":0,"id3":0}])
                self.assertEqual(query("SELECT `entry` FROM item_template WHERE (entry IN (%s)) LIMIT 2001",(7,)),[{"entry":7}])
                self.assertEqual(stream.call_count,1)
            self.assertEqual(path.read_bytes(),before)
            with patch("quest_manager_snapshot_sources.MAX_INDEX_ROWS",1):
                with self.assertRaisesRegex(ReviewError,"index exceeds"):
                    reader(path)("SELECT `entry` FROM item_template WHERE (entry IN (%s)) LIMIT 2001",(7,))
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("internal.sql",section("creature",SPAWN_FIELDS+("id","id1"),[dict(guid=1,id=7,id1=7)]))
            with self.assertRaisesRegex(ReviewError,"schema"):
                reader(path)("SELECT `id2` FROM creature WHERE (id1 IN (%s)) LIMIT 2001",(7,))

    def test_missing_and_unsupported(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"internal.zip"
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("internal.sql",section("item_template",("entry",),[{"entry":7}]))
            query=reader(path)
            with self.assertRaisesRegex(ReviewError,"schema"):
                query("SELECT `entry`,`name` FROM item_template WHERE (entry IN (%s)) LIMIT 2001",(7,))
            with self.assertRaisesRegex(ReviewError,"not observed"):
                query("SELECT `entry` FROM creature_template WHERE (entry IN (%s)) LIMIT 2001",(7,))
        for sql,params in (
            ("SELECT `entry` FROM item_template WHERE entry IN (%s) LIMIT 2001",(7,8)),
            ("SELECT `password` FROM item_template WHERE entry IN (%s) LIMIT 2001",(7,)),
            ("SELECT `entry` FROM characters WHERE entry IN (%s) LIMIT 2001",(7,)),
            ("SELECT `entry` FROM item_template WHERE entry IN (%s) LIMIT 2001; SELECT 1",(7,)),
            ("SELECT `entry` FROM item_template WHERE entry IN (%s) LIMIT 2001",("7",)),
        ):
            with self.assertRaises(ReviewError):
                lookup_spec(sql,params)

if __name__=="__main__":
    unittest.main()
