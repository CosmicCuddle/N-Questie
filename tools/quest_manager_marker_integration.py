"""CI-only synthetic NPC/GO marker append through the actual full compiler."""
import copy
import shutil
import sys
import tempfile
from pathlib import Path
from quest_manager_stage import projection, run_compile, executable, replace_once
from quest_manager_package import ROOTS, REQUIRED
from quest_manager_source_audit import diagnostic, read, reconcile
from quest_manager_marker_stage import select_reviewed, generate, expected_points
from quest_manager_review import ReviewError
from quest_manager_mapdata import OUTDOOR
from quest_manager_coordinates import attach
from test_quest_manager_coordinates import fixture as dbc_fixture

def main(log):
    original=projection(log);repo=Path.cwd();correction=Path("Compat/NQuestieExistingQuestCorrections.lua");validator=Path("cli/validate-335.lua")
    old=(repo/correction).read_bytes();original_validator=(repo/validator).read_bytes()
    wanted={("npc",197),("gameobject",1721)}
    with tempfile.TemporaryDirectory(prefix="nq-marker-compile-") as directory:
        root=Path(directory)
        for name in REQUIRED: shutil.copy2(repo/name,root/name)
        for name in ROOTS|{"cli"}: shutil.copytree(repo/name,root/name)
        shutil.copytree(repo/"tools/validation",root/"tools/validation")
        anchor=next(l for l in original_validator.decode("utf-8").splitlines() if "compiled 1203 levels 30/35" in l)
        script=replace_once(original_validator.decode("utf-8"),anchor,diagnostic(wanted)+chr(10)+anchor)
        (root/validator).write_text(script,encoding="utf-8")
        lua=executable("lua");base=run_compile(root,root/"base.log",lua);assert base[:4]==original[:4]
        compiled=read(root/"base.log",wanted);records=[]
        _,physical,width,height,left,top=OUTDOOR[1519]
        dbc=root/"WorldMapArea.dbc";dbc.write_bytes(dbc_fixture([(1,physical,1519,0,left,left-width,top,top-height,-1,0,0)]))
        for kind,eid in sorted(wanted):
            # Invented coordinates solely for testing the adapter.
            raw={"guid":1,"map":physical,"zoneId":1519,"areaId":1519,"phaseMask":1,"spawnMask":1,
                 "position_x":top-height*.30,"position_y":left-width*.20,"position_z":15}
            if kind=="npc": raw.update(id1=eid,id2=0,id3=0)
            else: raw["id"]=eid
            entity={"type":kind,"id":eid,"spawns":[{"raw":raw,"coordinateStatus":"unconverted","availability":"unverified"}]}
            row={"id":len(records)+1,"status":"Review required","dependencies":[entity],"issues":[]};attach([row],dbc)
            records.append(row)
        review=reconcile(records,compiled)
        selected=[{"kind":e["type"],"id":e["id"],"proposal":e["markerProposals"]}
                  for row in review["records"] for e in row["entities"]]
        # Exact evidence binding; identical shared references are coalesced.
        plans=select_reviewed(records+[copy.deepcopy(records[0])],compiled,selected)
        assert len(plans)==2
        changed=copy.deepcopy(selected);changed[0]["proposal"]["expectedOldPointsSha256"]="0"*64
        conflict=copy.deepcopy(records[0]);conflict["dependencies"][0]["spawns"][0]["raw"]["guid"]=2
        for rows,selection in [(records,changed),(records+[conflict],selected),(records,selected+selected[:1]),(records[:1],selected)]:
            try: select_reviewed(rows,compiled,selection)
            except ReviewError: pass
            else: raise AssertionError("Unsafe marker selection was accepted")
        print("NQ_MANAGER_REVIEWED_MARKER_SELECTION_PASS selected=2 rejected=4")
        addition=[];rules=[]
        for plan in plans:
            kind,eid=plan["kind"],plan["id"];db="npcData" if kind=="npc" else "objectData";keys="npcKeys" if kind=="npc" else "objectKeys";field=7 if kind=="npc" else 4
            rules.append(f"assert(ALLOWED.{db}[{eid}]==nil, 'protected marker overlap'); ALLOWED.{db}[{eid}]={{[{field}]=true}}")
            addition.extend(["","-- Synthetic CI marker only.","do","local candidate=(function()",generate([plan],kind),"end)()",
                f"QuestieCompat.RegisterCorrection('{db}',function()",
                "local db=QuestieLoader:ImportModule('QuestieDB')",
                f"local result,reason=candidate(db.{db},db.{keys})","assert(result,reason)","return result","end)","end",""])
        marker="local failures, passes = {}, 0"
        (root/validator).write_text(replace_once(script,marker,chr(10).join(rules)+chr(10)+marker),encoding="utf-8")
        (root/correction).write_bytes(old+chr(10).join(addition).encode("ascii"))
        stage=run_compile(root,root/"stage.log",lua);assert stage[:4]==base[:4]
        actual=read(root/"stage.log",wanted)
        for plan in plans:
            key=(plan["kind"],plan["id"])
            assert actual[key]["points"]==expected_points(plan) and actual[key]["exists"]
        assert (repo/correction).read_bytes()==old and (repo/validator).read_bytes()==original_validator
        print("NQ_MANAGER_FULL_MARKER_APPEND_PASS npc=1 gameobject=1 existingQuests="+str(len(base[0])))

if __name__=="__main__": main(sys.argv[1])
