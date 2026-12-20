"""Synthetic unit checks for the missing source adapter, no database access."""
import copy
import tempfile
import unittest
from pathlib import Path
from quest_manager_coordinates import attach
from quest_manager_mapdata import OUTDOOR
from quest_manager_npc_item_provision import prepare, generate, checks
from quest_manager_review import ReviewError
from test_quest_manager_coordinates import fixture

NPC=930001
ITEM=930002
OWNER=930003
QUEST=930004

class ProvisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        _,physical,width,height,left,top=OUTDOOR[1519]
        dbc=Path(self.tmp.name)/"WorldMapArea.dbc"
        dbc.write_bytes(fixture([(1,physical,1519,0,left,left-width,top,top-height,-1,0,0)]))
        self.npc={"type":"npc","id":NPC,"template":{"entry":NPC,"name":"Synthetic guide",
            "minlevel":10,"maxlevel":12,"rank":0,"faction":35,"npcflag":2},
            "spawns":[{"raw":{"guid":NPC,"id1":NPC,"id2":0,"id3":0,"map":physical,
                "zoneId":1519,"areaId":1519,"phaseMask":1,"spawnMask":1,
                "position_x":top-height*.4,"position_y":left-width*.6,"position_z":15},
                "coordinateStatus":"unconverted","availability":"unverified"}]}
        self.item={"type":"item","id":ITEM,"template":{"entry":ITEM,"name":"Synthetic document",
            "class":12,"subclass":0,"startquest":0},"spawns":[]}
        self.owner={"type":"npc","id":OWNER,"template":{"entry":OWNER,"lootid":OWNER},"spawns":[]}
        self.row={"id":QUEST,"status":"Review required","issues":[],
            "dependencies":[self.npc,self.item,self.owner],
            "lootEvidence":[{"item":ITEM,"candidates":[{"owner":{"type":"npc","id":OWNER},
                "lootTemplate":OWNER,"scope":"possible-static-loot","availability":"unverified",
                "path":[{"table":"creature_loot_template","row":{"Entry":OWNER,"Item":ITEM,
                "Reference":0,"Chance":100,"QuestRequired":1,"LootMode":1,"GroupId":0,
                "MinCount":1,"MaxCount":1}}]}]}]}
        self.rows={QUEST:{"startedByNpcs":[NPC],"itemObjectives":[ITEM]}}
        self.compiled={("npc",NPC):{"exists":False},("npc",OWNER):{"exists":True},("item",ITEM):{"exists":False}}
        attach([self.row],dbc)

    def test_static_plan_and_existing_sources_unchanged(self):
        before=copy.deepcopy(self.row)
        npcs,items=prepare([self.row],self.rows,self.compiled)
        self.assertEqual(self.row,before)
        self.assertEqual([p["id"] for p in npcs],[NPC])
        self.assertEqual([p["id"] for p in items],[ITEM])
        self.assertEqual(npcs[0]["minLevel"],10)
        self.assertEqual(npcs[0]["maxLevel"],12)
        self.assertEqual(npcs[0]["zoneID"],1519)
        self.assertEqual(items[0]["npcDrops"],[OWNER])
        self.assertIn("Synthetic guide",generate(npcs,items))
        self.assertIn("Synthetic document",generate(npcs,items))
        self.assertIn("compiled source metadata mismatch",checks(npcs,items))
        self.compiled["npc",NPC]["exists"]=True
        self.compiled["item",ITEM]["exists"]=True
        self.assertEqual(prepare([self.row],self.rows,self.compiled),([],[]))

    def test_npc_invalid_metadata_or_ambiguous_spawn_refused(self):
        for key,value in (("minlevel",13),("rank",5),("faction",0),("npcflag",-1)):
            row=copy.deepcopy(self.row);row["dependencies"][0]["template"][key]=value
            with self.subTest(field=key),self.assertRaises(ReviewError):
                prepare([row],self.rows,self.compiled)
        for key,value in (("id2",OWNER),("phaseMask",2),("spawnMask",3)):
            row=copy.deepcopy(self.row);row["dependencies"][0]["spawns"][0]["raw"][key]=value
            with self.subTest(field=key),self.assertRaises(ReviewError):
                prepare([row],self.rows,self.compiled)

    def test_item_unsupported_loot_refused(self):
        for key,value in (("Entry",OWNER+1),("Item",ITEM+1),("Reference",1),("GroupId",1),
                          ("LootMode",2),("Chance",0),("Chance",float("nan")),("MinCount",2)):
            row=copy.deepcopy(self.row)
            row["lootEvidence"][0]["candidates"][0]["path"][0]["row"][key]=value
            with self.subTest(field=key,value=value),self.assertRaises(ReviewError):
                prepare([row],self.rows,self.compiled)

    def test_item_start_and_missing_owner_refused(self):
        row=copy.deepcopy(self.row);row["dependencies"][1]["template"]["startquest"]=QUEST
        with self.assertRaises(ReviewError):prepare([row],self.rows,self.compiled)
        self.compiled["npc",OWNER]["exists"]=False
        with self.assertRaises(ReviewError):prepare([self.row],self.rows,self.compiled)

    def test_direct_gameobject_loot_and_typed_identity(self):
        row=copy.deepcopy(self.row)
        obj=OWNER+1
        row["dependencies"].append({"type":"gameobject","id":obj,
            "template":{"entry":obj,"type":3,"Data1":42},"spawns":[]})
        link=copy.deepcopy(row["lootEvidence"][0]["candidates"][0])
        link["owner"]={"type":"gameobject","id":obj}
        link["lootTemplate"]=42
        link["path"][0]["table"]="gameobject_loot_template"
        link["path"][0]["row"]["Entry"]=42
        row["lootEvidence"][0]["candidates"].append(link)
        compiled={**self.compiled,("gameobject",obj):{"exists":True}}
        npcs,items=prepare([row],self.rows,compiled)
        self.assertEqual(items[0]["npcDrops"],[OWNER])
        self.assertEqual(items[0]["objectDrops"],[obj])
        self.assertIn("objectDrops={"+str(obj)+"}",generate(npcs,items))
        row["lootEvidence"][0]["candidates"]=[link]
        npcs,items=prepare([row],self.rows,compiled)
        self.assertEqual(items[0]["npcDrops"],[])
        self.assertNotIn("npcDrops={}",generate(npcs,items))
        for key,value in (("Data1",43),("entry",obj+1),("type",10)):
            bad=copy.deepcopy(row);bad["dependencies"][-1]["template"][key]=value
            with self.subTest(field=key),self.assertRaises(ReviewError):
                prepare([bad],self.rows,compiled)
        compiled["gameobject",obj]["exists"]=False
        with self.assertRaises(ReviewError):prepare([row],self.rows,compiled)

    def test_bounded_reference_loot_path(self):
        row=copy.deepcopy(self.row)
        link=row["lootEvidence"][0]["candidates"][0]
        leaf=copy.deepcopy(link["path"][0]["row"])
        first={**leaf,"Item":0,"Reference":-41,"QuestRequired":0}
        second={**first,"Entry":41,"Reference":42}
        leaf["Entry"]=42
        link["path"]=[{"table":"creature_loot_template","row":first},
                      {"table":"reference_loot_template","row":second},
                      {"table":"reference_loot_template","row":leaf}]
        npcs,items=prepare([row],self.rows,self.compiled)
        self.assertEqual(items[0]["npcDrops"],[OWNER])
        self.assertEqual(items[0]["objectDrops"],[])
        self.assertIn("npcDrops={"+str(OWNER)+"}",generate(npcs,items))
        for index,key,value in ((0,"Reference",43),(1,"GroupId",1),(1,"QuestRequired",1),
                                (1,"MaxCount",2),(1,"Chance",0),(2,"Reference",1),
                                (2,"Item",ITEM+1),(2,"LootMode",2),(2,"Chance",0.0000001)):
            bad=copy.deepcopy(row)
            bad["lootEvidence"][0]["candidates"][0]["path"][index]["row"][key]=value
            with self.subTest(index=index,field=key),self.assertRaises(ReviewError):
                prepare([bad],self.rows,self.compiled)
        cycle=copy.deepcopy(row)
        steps=cycle["lootEvidence"][0]["candidates"][0]["path"]
        steps[1]["row"]["Reference"]=41
        steps[2]["row"]["Entry"]=41
        with self.assertRaises(ReviewError):
            prepare([cycle],self.rows,self.compiled)
        broken=copy.deepcopy(row)
        broken["lootEvidence"][0]["candidates"][0]["path"][1]["table"]="gameobject_loot_template"
        with self.assertRaises(ReviewError):
            prepare([broken],self.rows,self.compiled)

    def test_generated_sources_actual_loader_compiler(self):
        import shutil
        import subprocess
        if not shutil.which("lua5.1"):self.skipTest("Lua 5.1 available in Linux overlay CI")
        row=copy.deepcopy(self.row)
        obj=930005
        row["dependencies"].append({"type":"gameobject","id":obj,
            "template":{"entry":obj,"type":3,"Data1":42},"spawns":[]})
        link=copy.deepcopy(row["lootEvidence"][0]["candidates"][0])
        link["owner"]={"type":"gameobject","id":obj}
        link["lootTemplate"]=42
        leaf={**link["path"][0]["row"],"Entry":43}
        root={**leaf,"Entry":42,"Item":0,"Reference":43,"QuestRequired":0}
        link["path"]=[{"table":"gameobject_loot_template","row":root},
                      {"table":"reference_loot_template","row":leaf}]
        row["lootEvidence"][0]["candidates"].append(link)
        npcs,items=prepare([row],self.rows,{**self.compiled,("gameobject",obj):{"exists":True}})
        target=Path(self.tmp.name)/"synthetic-source.lua"
        target.write_text(
            'NQuestieCustomQuestData={revision=1,sources={npcs={},objects={},items={}},quests={'
            '[930004]={name="Synthetic source quest",requiredLevel=10,questLevel=12,zoneOrSort=1519,'
            'requiredRaces=0,requiredClasses=0,questFlags=0,specialFlags=0,'
            'startedByNpcs={930001},finishedByNpcs={930001},itemObjectives={930002}}}}'
            +generate(npcs,items),encoding="ascii")
        subprocess.run(["lua5.1","tests/compat/nq_manager_source_compiled.lua",str(target)],check=True,timeout=30)

    def test_conflicting_shared_source_refused(self):
        second=copy.deepcopy(self.row);second["id"]=QUEST+1
        second["dependencies"][0]["template"]["name"]="Conflicting synthetic guide"
        with self.assertRaises(ReviewError):
            prepare([self.row,second],{**self.rows,QUEST+1:self.rows[QUEST]},self.compiled)

if __name__=="__main__":unittest.main()
