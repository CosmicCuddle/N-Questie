"""Independent private archive-to-compiler smoke; no real database or SQL execution."""
from pathlib import Path
import zipfile
from quest_manager_chains import review_snapshot
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS
from quest_manager_dependencies import NPC_FIELDS, ITEM_FIELDS, SPAWN_FIELDS
from quest_manager_conditions import FIELDS as CONDITION_FIELDS
from quest_manager_test_bundle import verify, DATA
from test_quest_manager_snapshot_sources import section
from test_quest_manager_ordinary import fixture

def exercise(root,prepare,compile_bundle):
    # A single ordinary NPC quest with already-present public client entities.
    # All observations are invented. The archive stays inside the disposable
    # integration workspace; it is never offered as a database import.
    qid=920301
    row=fixture(qid,"npc")
    source=dict(row["source"],QuestSortID=9,AllowableRaces=1101,
                RequiredNpcOrGo1=6,RequiredNpcOrGoCount1=3,
                RequiredNpcOrGo2=257,RequiredNpcOrGoCount2=2)
    sql=section("quest_template",QUEST_FIELDS,[source])
    sql+=section("quest_template_addon",ADDON_FIELDS+("BreadcrumbForQuestId",),[row["addon"]])
    for table in ("creature_queststarter","creature_questender"):
        sql+=section(table,("id","quest"),[dict(id=197,quest=qid)])
    for table in ("gameobject_queststarter","gameobject_questender"):
        sql+=section(table,("id","quest"),[dict(id=1721,quest=123)])
    sql+=section("item_template",ITEM_FIELDS,[dict(entry=182,name="Synthetic unused item")])
    sql+=section("creature_template",NPC_FIELDS,[
        dict(entry=i,name="Synthetic NPC",minlevel=10,maxlevel=12,faction=35) for i in (6,197,257)])
    sql+=section("creature",SPAWN_FIELDS+("id",),[
        dict(guid=i,id=i,phaseMask=1,spawnMask=1) for i in (6,197,257)])
    sql+=section("conditions",CONDITION_FIELDS,[
        dict(SourceTypeOrReferenceId=19,SourceEntry=123,ScriptName="")])
    path=Path(root)/"offline-internal-fixture.zip"
    with zipfile.ZipFile(path,"w") as archive:
        archive.writestr("internal.sql",sql)
    before=path.read_bytes()
    records=review_snapshot([qid,66001],path,collect_sources=True)
    assert len(records)==2
    selected=next(r for r in records if r["id"]==qid)
    assert selected["conditionEvidence"]["status"]=="No direct rows observed"
    assert {e["id"] for e in selected["dependencies"]}=={6,197,257}
    workspace,inputs,preview=prepare(records)
    try:
        assert preview["addedRecords"]==[qid]
        assert {r["id"]:r["status"] for r in preview["guidedOutcomes"]}=={qid:"New quest",66001:"Protected"}
        assert not preview["installationApproved"]
        target=Path(root)/"offline-fixture.nqtest.zip"
        result=compile_bundle(*inputs,bundle_target=target)
        checked=verify(target)
        assert result["compilerValidation"]=="passed-isolated"
        assert result["addedRecords"]==[qid] and result["existingRecords"]==9164
        assert result["protectedHiddenIds"]==1433 and not result["installationApproved"]
        assert checked["changedFiles"]==[DATA] and checked["runtimeFiles"]==574
        assert not checked["installationApproved"] and path.read_bytes()==before
        print("NQ_MANAGER_OFFLINE_ARCHIVE_TO_BUNDLE_PASS added=1 existing=9164 protected=1433")
    finally:
        workspace.cleanup()
