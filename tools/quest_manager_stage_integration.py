"""Synthetic receipt-to-full-compiler integration; no private data."""
import tempfile
import shutil
import sys
from pathlib import Path
from quest_manager_package import ROOTS, REQUIRED, build
from quest_manager_editor import Drafts
from quest_manager_master import save as save_master
from quest_manager_approval import inspect, save as save_approval
from quest_manager_stage import compile_review, prepare_guided, compare_existing
from quest_manager_test_bundle import verify, recover, STAGED, ROLLBACK, DATA, CORRECTION
import zipfile
from test_quest_manager_ordinary import fixture
from test_quest_manager_coordinates import fixture as dbc_fixture
from quest_manager_coordinates import attach
from quest_manager_mapdata import OUTDOOR

IDS=(920301,920302,920303)
STARTERS=(197,823,2229)

def fixtures():
    rows=[fixture(q,k) for q,k in zip(IDS,("npc","item","gameobject"))]
    # Existing public client entity IDs; all source observations here are
    # synthetic, and MUST NOT be mistaken for verified live source evidence.
    for row,starter,zone in zip(rows,STARTERS,(9,9,267)):
        row["source"]["QuestSortID"]=zone
        row["source"]["AllowableRaces"]=1101 if starter!=2229 else 690
        row["relationships"]={"starts":[{"type":"npc","id":starter}],"ends":[{"type":"npc","id":starter}]}
        row["dependencies"]=[]
        def dep(kind,eid):
            if not any(d["type"]==kind and d["id"]==eid for d in row["dependencies"]):
                row["dependencies"].append({"type":kind,"id":eid,"template":{"entry":eid},"spawns":[{"raw":{"guid":eid}}] if kind!="item" else []})
        dep("npc",starter)
        for key in ("RequiredNpcOrGo1","RequiredNpcOrGo2","RequiredNpcOrGoCount1","RequiredNpcOrGoCount2","RequiredItemId1","RequiredItemCount1"):
            row["source"][key]=0
        if row["id"]==IDS[0]:
            row["source"].update(RequiredNpcOrGo1=6,RequiredNpcOrGoCount1=3,RequiredNpcOrGo2=257,RequiredNpcOrGoCount2=2)
            dep("npc",6);dep("npc",257)
        elif row["id"]==IDS[1]:
            row["source"].update(RequiredItemId1=182,RequiredItemCount1=1)
            row["lootEvidence"]=[{"item":182,"candidates":[{"owner":{"type":"npc","id":6}}]}]
            dep("item",182);dep("npc",6)
        else:
            row["source"].update(RequiredNpcOrGo1=-1721,RequiredNpcOrGoCount1=1,RequiredNpcOrGo2=-1722,RequiredNpcOrGoCount2=1)
            dep("gameobject",1721);dep("gameobject",1722)
    return rows


def comparison_fixture():
    source={"LogTitle":"Fixture source","MinLevel":1,"QuestLevel":-1,"AllowableRaces":1,
            "QuestSortID":9,"Flags":0,"StartItem":0}
    source.update({f"RequiredNpcOrGo{i}":0 for i in range(1,5)})
    source.update({f"RequiredItemId{i}":0 for i in range(1,7)})
    source.update(RequiredNpcOrGo1=6,RequiredNpcOrGo2=-1721,RequiredItemId1=182)
    row={"source":source,"addon":{"AllowableClasses":0,"SpecialFlags":0},
         "relationships":{"starts":[{"type":"npc","id":197}],"ends":[{"type":"npc","id":197}]}}
    fields=("197/-/-","197/-/-","6","1721","182","-","-","-","1","0","9","0","-","-","-","-","0","0","0","0")
    result=compare_existing(row,"Fixture source",fields,"01ffff")
    assert result["differences"]==[] and result["unavailable"]==[]
    assert "Objective counts" in result["notCompared"]
    changed=list(fields);changed[2]="257";changed[9]="-"
    result=compare_existing(row,"Different",tuple(changed),"02ffff")
    assert {d["field"] for d in result["differences"]}=={"Quest title","Minimum level","NPC objective IDs","Class mask"}
    assert next(d for d in result["differences"] if d["field"]=="Class mask")["questie"]=="-"
    row["relationships"]["ends"]=[]
    result=compare_existing(row,"Fixture source",fields,"01ffff")
    assert "NPC / gameobject finishers" in result["unavailable"]
    print("NQ_MANAGER_EXISTING_COMPARISON_PASS matches differences unknowns signedLevels")

def main(log):
    comparison_fixture()
    log=Path(log).resolve();repo=Path.cwd()
    with tempfile.TemporaryDirectory(prefix="nq-receipt-fixture-") as directory:
        root=Path(directory);base=root/"Questie-335";base.mkdir()
        for name in REQUIRED: shutil.copy2(repo/name,base/name)
        for name in ROOTS: shutil.copytree(repo/name,base/name)
        from quest_manager_baseline import create,verify as verify_baseline
        from unittest.mock import patch
        portable=root/"portable-baseline";pin=create(repo,portable)
        assert len(verify_baseline(portable,pin)["runtime"])==574
        # Git is required only to assemble the trusted build; no Git command
        # may run during preparation or compilation from this pinned copy.
        def portable_prepare(records):
            with patch("quest_manager_stage.git",side_effect=AssertionError("Git used in portable preparation")):
                return prepare_guided(records,repo=portable,baseline_sha=pin)
        def portable_compile(*args,**kwargs):
            with patch("quest_manager_stage.git",side_effect=AssertionError("Git used in portable compilation")):
                return compile_review(*args,repo=portable,baseline_sha=pin,**kwargs)
        rows=fixtures()
        # Invented position and DBC fixture, using actual client map geometry.
        # This is not a real world spawn or an approved marker.
        _,physical,width,height,left,top=OUTDOOR[1519]
        dbc=root/"WorldMapArea.dbc"
        dbc.write_bytes(dbc_fixture([(1,physical,1519,0,left,left-width,top,top-height,-1,0,0)]))
        entity=next(e for e in rows[0]["dependencies"] if e["type"]=="npc" and e["id"]==197)
        entity["spawns"]=[{"raw":{"guid":1,"id1":197,"id2":0,"id3":0,"map":physical,"zoneId":1519,"areaId":1519,
                                 "phaseMask":1,"spawnMask":1,"position_x":top-height*.30,"position_y":left-width*.20,"position_z":15},
                           "coordinateStatus":"unconverted","availability":"unverified"}]
        rows[0]["issues"]=[]
        for dep in rows[0]["dependencies"]:
            for spawn in dep.get("spawns",[]):
                spawn.setdefault("coordinateStatus","unverified")
        # Separate synthetic absent source, used both as objective and finisher.
        new_object=920311
        objrow=rows[2]
        objrow["source"]["RequiredNpcOrGo2"]=-new_object
        objrow["relationships"]["ends"]=[{"type":"gameobject","id":new_object}]
        objrow["dependencies"]=[e for e in objrow["dependencies"] if e["id"]!=1722 or e["type"]!="gameobject"]
        objrow["dependencies"].append({"type":"gameobject","id":new_object,
            "template":{"entry":new_object,"name":"Synthetic missing object","type":10},
            "spawns":[{"raw":{"guid":920311,"id":new_object,"map":physical,"zoneId":1519,"areaId":1519,
                "phaseMask":1,"spawnMask":1,"position_x":top-height*.40,"position_y":left-width*.60,"position_z":15},
                "coordinateStatus":"unconverted","availability":"unverified"}]})
        objrow["issues"]=[]
        for dep in objrow["dependencies"]:
            for spawn in dep.get("spawns",[]):spawn.setdefault("coordinateStatus","unverified")
        new_npc,new_item=920312,920313
        npcrow=rows[0]
        npcrow["source"]["RequiredNpcOrGo2"]=new_npc
        npcrow["dependencies"]=[e for e in npcrow["dependencies"] if e["type"]!="npc" or e["id"]!=257]
        npcrow["dependencies"].append({"type":"npc","id":new_npc,
            "template":{"entry":new_npc,"name":"Synthetic missing NPC","minlevel":10,"maxlevel":12,"rank":1,"faction":35,"npcflag":2},
            "spawns":[{"raw":{"guid":920312,"id1":new_npc,"id2":0,"id3":0,"map":physical,"zoneId":1519,"areaId":1519,
                "phaseMask":1,"spawnMask":1,"position_x":top-height*.55,"position_y":left-width*.45,"position_z":15},
                "coordinateStatus":"unconverted","availability":"unverified"}]})
        itemrow=rows[1]
        itemrow["source"]["RequiredItemId1"]=new_item
        itemrow["dependencies"]=[e for e in itemrow["dependencies"] if e["type"]!="item" or e["id"]!=182]
        itemrow["dependencies"].append({"type":"item","id":new_item,"template":{"entry":new_item,"name":"Synthetic missing item","class":12,"subclass":0,"startquest":0},"spawns":[]})
        # NPC 6 is both the kill objective of 920301 and the direct loot
        # owner of 920302. Every record that names it must carry one coherent
        # synthetic source template, or the shared-template guard refuses.
        for shared in rows:
            for owner in shared["dependencies"]:
                if owner["type"]=="npc" and owner["id"]==6:
                    owner["template"]["lootid"]=6
        itemrow["lootEvidence"]=[{"item":new_item,"candidates":[{"owner":{"type":"npc","id":6},"lootTemplate":6,
            "scope":"possible-static-loot","availability":"unverified","path":[{"table":"creature_loot_template","row":{
                "Entry":6,"Item":new_item,"Reference":0,"Chance":100,"QuestRequired":1,"LootMode":1,"GroupId":0,"MinCount":1,"MaxCount":1}}]}]}]
        attach([npcrow,objrow],dbc)
        # Mixed batch: preserve every requested disposition, but compile only
        # supported new IDs after the GUI explicitly confirms that subset.
        existing={"id":1200,"status":"Review required","name":"Existing synthetic source"}
        protected={"id":66001,"status":"Excluded"}
        missing={"id":920399,"status":"Unverified"}
        unsupported=fixture(920398,"npc")
        unsupported["source"]["Flags"]=1
        from quest_manager_effective_integration import reviewed
        title_row=reviewed(6,"Synthetic combined database title")
        workspace,inputs,guided_preview=portable_prepare(rows+[existing,protected,missing,unsupported,title_row])
        dispositions=guided_preview.pop("guidedOutcomes")
        title_review=guided_preview.pop("guidedTitleReview")
        assert title_review and title_review["binding"]["proposal"]["mode"]=="source-title"
        assert [r["id"] for r in title_review["binding"]["proposal"]["records"]]==[6]
        outcomes={entry["id"]:entry["status"] for entry in dispositions}
        existing_result=next(entry for entry in dispositions if entry["id"]==1200)
        assert existing_result["comparison"]["unavailable"] and not existing_result["comparison"]["differences"]
        assert "Objective counts" in existing_result["comparison"]["notCompared"]
        assert outcomes=={**{qid:"New quest" for qid in IDS},1200:"Existing quest",66001:"Protected",920399:"Unavailable",920398:"Needs review",6:"Existing quest"}
        receipt,master,package,evidence=map(Path,inputs)
        assert guided_preview["addedRecords"]==list(IDS) and not guided_preview["installationApproved"]
        assert all(path.is_file() and Path(workspace.name) in path.parents for path in (receipt,master,package,evidence))
        bundle=root/"fixture.nqtest.zip"
        report=portable_compile(receipt,master,package,evidence,bundle_target=bundle)
        # Fresh compiler logs include timing diagnostics; their raw SHA256
        # values bind individual runs, not deterministic report equivalence.
        # Both runs independently validate complete baseline/staged projections.
        from re import fullmatch
        log_hashes={"baselineCompiledSha256","stagedCompiledSha256"}
        for key in log_hashes:
            assert fullmatch(r"[0-9a-f]{64}",guided_preview[key])
            assert fullmatch(r"[0-9a-f]{64}",report[key])
        assert {k:v for k,v in guided_preview.items() if k not in log_hashes}=={
            k:v for k,v in report.items() if k not in log_hashes}
        print("NQ_MANAGER_GUIDED_PREPARATION_PASS internalFiles=4 quests=3")
        provisioned=report["sourceProvisioning"]["objects"]
        assert len(provisioned)==1 and provisioned[0]["id"]==new_object and provisioned[0]["name"]=="Synthetic missing object"
        assert provisioned[0]["zoneID"]==1519 and len(provisioned[0]["points"])==1
        assert not report["sourceProvisioning"]["installationApproved"]
        assert [p["id"] for p in report["sourceProvisioning"]["npcs"]]==[new_npc]
        assert [p["id"] for p in report["sourceProvisioning"]["items"]]==[new_item]
        assert report["sourceProvisioning"]["items"][0]["npcDrops"]==[6]
        print("NQ_MANAGER_MISSING_GAMEOBJECT_PROVISION_PASS objectives=1 finishers=1 objects=1")
        print("NQ_MANAGER_MISSING_NPC_ITEM_PROVISION_PASS npcs=1 items=1 directLootOwners=1")
        verified=verify(bundle)
        assert verified["runtimeFiles"]==574 and verified["changedFiles"]==[DATA] and not verified["installationApproved"]
        with zipfile.ZipFile(bundle) as z:
            for path in base.rglob("*"):
                if path.is_file():
                    name=path.relative_to(base).as_posix()
                    assert z.read(ROLLBACK+name)==path.read_bytes()
                    if name!=DATA: assert z.read(STAGED+name)==path.read_bytes()
            assert z.read(STAGED+DATA).startswith(z.read(ROLLBACK+DATA))
        for staged,prefix in ((False,ROLLBACK),(True,STAGED)):
            destination=root/("recovered-test" if staged else "recovered-baseline")
            recover(bundle,destination,staged=staged)
            with zipfile.ZipFile(bundle) as z:
                for path in base.rglob("*"):
                    if path.is_file():
                        name=path.relative_to(base).as_posix()
                        assert (destination/"Questie-335"/name).read_bytes()==z.read(prefix+name)
        print("NQ_MANAGER_TEST_BUNDLE_RECOVERY_PASS filesPerCopy=574 copies=2")
        audit=report["sourceMarkerReview"]
        assert audit["markerApproval"] is False and len(audit["records"])==3
        entities=[e for r in audit["records"] for e in r["entities"]]
        assert any(e["type"]=="npc" and e["clientExists"] and e["compiledPoints"] for e in entities)
        assert any(e["type"]=="gameobject" and e["clientExists"] and e["compiledPoints"] for e in entities)
        assert any(e["type"]=="item" and e["id"]==new_item and e["clientExists"] and e["clientDirectLootOwners"] for e in entities)
        assert any(e.get("status")=="marker review required" for e in entities)
        marker=next(e["markerProposals"] for e in audit["records"][0]["entities"] if e["type"]=="npc" and e["id"]==197)
        assert not marker["markerApproval"] and len(marker["proposedAppend"])==1
        assert marker["proposedAppend"][0]["areaId"]==1519
        assert marker["proposedAppend"][0]["percentX"]==20 and marker["proposedAppend"][0]["percentY"]==30
        print("NQ_MANAGER_STATIC_MARKER_PROPOSAL_PASS synthetic=1 runtimeChanges=0")
        # Repeat the exact receipt-bound compilation with the explicitly reviewed
        # marker on a starter/ender that also receives new reverse links.
        selection=[{"kind":"npc","id":197,"proposal":marker}]
        combined_bundle=root/"combined.nqtest.zip"
        from quest_manager_review import ReviewError
        import copy
        unconfirmed=copy.deepcopy(title_review);unconfirmed["binding"]["proposal"]["records"][0]["operation"]["replacement"]="Changed after review"
        try:
            portable_compile(receipt,master,package,evidence,marker_selection=selection,bundle_target=combined_bundle,title_review=unconfirmed)
        except ReviewError:pass
        else:raise AssertionError("Changed title review accepted")
        assert not combined_bundle.exists()
        combined=portable_compile(receipt,master,package,evidence,marker_selection=selection,bundle_target=combined_bundle,title_review=title_review)
        assert combined["sourceProvisioning"]==report["sourceProvisioning"]
        assert combined["titleStaging"]["changedIds"]==[6] and combined["titleStaging"]["binding"]==title_review["binding"]
        assert combined["titleStaging"]["stagedCorrectionSha256"]==combined["markerStaging"]["stagedCorrectionSha256"]
        assert combined["addedRecords"]==list(IDS) and combined["existingRecords"]==9164
        assert combined["protectedHiddenIds"]==1433 and not combined["installationApproved"]
        assert combined["markerStaging"]["selected"]==selection
        assert combined["markerStaging"]["status"]=="passed-isolated"
        assert not combined["markerStaging"]["installationApproved"]
        after=next(e for e in combined["sourceMarkerReview"]["records"][0]["entities"] if e["type"]=="npc" and e["id"]==197)
        assert not after["markerProposals"]["proposedAppend"]
        assert after["serverSpawns"][0]["status"]=="coordinate candidate matches"
        assert len(after["compiledPoints"])==len(marker["expectedOldPoints"])+1
        print("NQ_MANAGER_COMBINED_QUEST_MARKER_PASS added=3 markerEntities=1 existing=9164")
        print("NQ_MANAGER_COMBINED_TITLE_ADDITIONS_PASS added=3 titles=1 markers=1")
        print("NQ_MANAGER_PINNED_BASELINE_NO_GIT_PASS runtimeFiles=574 added=3 titles=1 markers=1")
        combined_verified=verify(combined_bundle)
        assert combined_verified["runtimeFiles"]==574
        assert combined_verified["changedFiles"]==sorted([DATA,CORRECTION])
        assert not combined_verified["installationApproved"]
        with zipfile.ZipFile(combined_bundle) as z:
            for path in base.rglob("*"):
                if not path.is_file(): continue
                name=path.relative_to(base).as_posix()
                original=path.read_bytes()
                assert z.read(ROLLBACK+name)==original
                candidate=z.read(STAGED+name)
                if name in (DATA,CORRECTION):
                    assert candidate.startswith(original) and len(candidate)>len(original)
                else:
                    assert candidate==original
        for staged,prefix in ((False,ROLLBACK),(True,STAGED)):
            destination=root/("combined-recovered-test" if staged else "combined-recovered-baseline")
            recover(combined_bundle,destination,staged=staged)
            with zipfile.ZipFile(combined_bundle) as z:
                for path in base.rglob("*"):
                    if path.is_file():
                        name=path.relative_to(base).as_posix()
                        assert (destination/"Questie-335"/name).read_bytes()==z.read(prefix+name)
        print("NQ_MANAGER_COMBINED_BUNDLE_RECOVERY_PASS filesPerCopy=574 changed=2 copies=2")

        print("NQ_MANAGER_COMPILED_SOURCE_MARKER_REVIEW_PASS")
        print("NQ_MANAGER_TEST_BUNDLE_ROLLBACK_PASS runtimeFiles=574 changed=1")
        assert report["compilerValidation"]=="passed-isolated" and not report["installationApproved"]
        assert report["addedRecords"]==list(IDS) and report["existingRecords"]==9164 and report["protectedHiddenIds"]==1433
        print(f"NQ_MANAGER_FULL_STAGED_COMPILE_PASS existing={report['existingRecords']} added=3 hidden=1399 hiddenAbsent=34")
        print("NQ_MANAGER_RECEIPT_BOUND_COMPILER_PASS")
        workspace.cleanup()
        assert not Path(workspace.name).exists()
        from quest_manager_snapshot_integration import exercise as exercise_snapshot
        exercise_snapshot(root,portable_prepare,portable_compile)

if __name__=="__main__": main(sys.argv[1])
