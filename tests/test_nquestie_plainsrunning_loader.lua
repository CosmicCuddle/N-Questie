-- Disposable fixture: real approved quest IDs and source relationships, stub
-- entity records only. No actual spawn coordinates or production DB writes.
local manifest=dofile("Compat/NQuestiePlainsrunningSourceManifest.lua")
local project=dofile("Compat/NQuestiePlainsrunningProjection.lua")
local Q={name=1,startedBy=2,finishedBy=3,requiredLevel=4,questLevel=5,requiredRaces=6,
    requiredClasses=7,objectives=10,preQuestGroup=12,preQuestSingle=13,exclusiveTo=16,
    zoneOrSort=17,nextQuestInChain=22,questFlags=23,specialFlags=24,parentQuest=25}
local N={name=1,questStarts=10,questEnds=11}
local G={questStarts=2,questEnds=3}
local registry,db
local checks=0
local function check(value,label)
    checks=checks+1;assert(value,label)
end
local function contains(list,id)
    for _,v in ipairs(list or {}) do if v==id then return true end end
    return false
end
local function fixture()
    registry={}
    db={questKeys=Q,npcKeys=N,objectKeys=G,questData={[437]={}},npcData={},objectData={},itemData={}}
    for _,id in ipairs({3057,3690,91000,7875,11823,10428,5769,5286,4658,4659,2121,1868,1869}) do
        db.npcData[id]={[N.name]="Fixture entity",[N.questStarts]={23},[N.questEnds]={24}}
    end
    for _,id in ipairs({8831,4589,91000,91001,91002}) do db.itemData[id]={} end
    QuestieLoader={ImportModule=function(_,name) assert(name=="QuestieDB");return db end}
    QuestieCompat={Is335=true,RegisterCorrection=function(kind,fn) registry[kind]=fn end}
    NQuestieCustomQuestData={quests=project(manifest)}
    NQuestieCustomQuestData.quests[2001]={name="Ravenclaw Cleanup",requiredLevel=12,questLevel=16,
        zoneOrSort=130,requiredRaces=690,questFlags=8,preQuestSingle={437},
        startedByNpcs={2121},finishedByNpcs={2121},killNpcs={1868,1869}}
end
local function load()
    dofile("tests/compat/nq_plainsrunning_loader_candidate.lua")
    return registry.questData()
end
local function reject(q,label)
    for id in pairs(manifest.quests) do check(q[id]==nil,label.." "..id) end
    check(q[2001]~=nil,"existing Ravenclaw survives refusal")
    check(not registry.npcData()[91000],"no partial Elder relationships")
end
fixture()
local quests=load()
for id in pairs(manifest.quests) do
    local q=assert(quests[id],"missing "..id)
    check(q[Q.zoneOrSort]==-1011 and q[Q.requiredRaces]==32 and q[Q.specialFlags]==0,"category/race/flags")
end
check(quests[91100][Q.nextQuestInChain]==91000 and not quests[91000][Q.preQuestSingle],"optional breadcrumb")
check(#quests[91007][Q.preQuestGroup]==4 and quests[91007][Q.preQuestGroup][4]==91006,"all reward prerequisites")
check(quests[91004][Q.parentQuest]==nil,"no false parent-only gate")
check(quests[91008][Q.finishedBy][1][1]==91000,"final Elder turn-in")
check(quests[91001][Q.objectives][3][4][1]==91001,"ordered item")
check(quests[91005][Q.objectives][1][1][1]==4658,"ordinary kill")
local credit=quests[91003][Q.objectives]
check(credit[1]==nil and #credit[5]==3,"scripted credit category only")
check(credit[5][1][1][1]==7875 and credit[5][1][2]==91002,"real destination separate from credit root")
check(credit[5][2][1][1]==11823 and credit[5][3][1][1]==10428,"ordered regional destinations")
check(quests[91007][Q.objectives][5][1][1][1]==5769,"Hamuul first")
local npc=registry.npcData()
check(contains(npc[91000][N.questEnds],91008) and contains(npc[91000][N.questEnds],24),"reverse links preserve old entries")
check(not npc[91001] and not db.npcData[91001],"no virtual NPC spawn or reverse row")
check(not contains(db.npcData[91000][N.questEnds],91008),"no raw NPC changes")
fixture();db.npcData[5769]=nil;reject(load(),"missing Hamuul")
fixture();db.questData[91004]={};reject(load(),"existing quest collision")
fixture();NQuestieCustomQuestData.quests[91003].scriptedCredits[1]={91002,91002};reject(load(),"fake virtual target")
fixture();NQuestieCustomQuestData.quests[91003].scriptedCredits[2]=nil;reject(load(),"missing credit slot")
fixture();NQuestieCustomQuestData.quests[91007].itemObjectives={8831};reject(load(),"mixed objective categories")
fixture();local full={};for i=1,255 do full[i]=300000+i end
db.npcData[91000][N.questEnds]=full;reject(load(),"reverse index full")
fixture();NQuestieCustomQuestData.quests[91000]=nil;reject(load(),"incomplete chain")
print("NQ_PLAINSRUNNING_LOADER_CANDIDATE_PASS checks="..checks)
