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

-- Source admission must not roll back the unrelated, already-established
-- custom source batch. These deliberately invented coordinates are used
-- only in the disposable fixture, never exported or loaded by the addon.
local sourceProject=dofile("Compat/NQuestiePlainsrunningSourceProjection.lua")
local before=checks
local function sourceFixture()
    fixture()
    db.npcKeys.minLevel=2;db.npcKeys.maxLevel=3;db.npcKeys.rank=4
    db.npcKeys.npcFlags=5;db.npcKeys.zoneID=6;db.npcKeys.spawns=7
    db.itemKeys={name=1,class=2,subClass=3,npcDrops=4,objectDrops=5}
    db.npcData[91000]=nil
    for _,id in ipairs({91000,91001,91002}) do db.itemData[id]=nil end
    for _,id in ipairs({7726,5254,780,670,5419,5420,5421}) do db.npcData[id]={} end
    local data=NQuestieCustomQuestData
    data.plainsrunningSources=assert(sourceProject({verified=true,areaId=215,uiMapId=1412,physicalMap=1,x=50,y=50}))
    data.sources={items={[920002]={name="Independent synthetic item",npcDrops={3057}}}}
    data.quests[920001]={name="Independent synthetic quest",requiredLevel=1,questLevel=1,
        zoneOrSort=215,requiredRaces=0,questFlags=0,startedByNpcs={3057},
        finishedByNpcs={3057},itemObjectives={920002}}
    return data
end
check(sourceProject(nil)==nil,"missing Elder point refused")
check(sourceProject({verified=false,areaId=215,uiMapId=1412,physicalMap=1,x=50,y=50})==nil,"unverified point refused")
check(sourceProject({verified=true,areaId=215,uiMapId=1412,physicalMap=1,x=-1,y=50})==nil,"out of bounds point refused")
sourceFixture()
quests=load()
for id in pairs(manifest.quests) do check(quests[id]~=nil,"provisioned quest "..id) end
check(db.npcData[91000] and db.npcData[91000][N.spawns][215][1][1]==50,"fixture Elder point")
check(db.itemData[91000] and db.itemData[91001] and db.itemData[91002],"three provisioned items")
check(not db.itemData[91003],"junk not provisioned as objective")
check(quests[920001] and db.itemData[920002],"base batch retained")
local function rejectSources(label)
    local q=load()
    for id in pairs(manifest.quests) do check(q[id]==nil,label.." "..id) end
    check(q[2001] and q[920001] and db.itemData[920002],"unrelated base sources preserved")
    check(not db.npcData[91000] and not db.itemData[91000] and not db.itemData[91001] and not db.itemData[91002],"no partial source provision")
end
sourceFixture();db.npcData[7726]=nil;rejectSources("missing loot NPC")
sourceFixture();NQuestieCustomQuestData.quests[91007]=nil;rejectSources("incomplete pilgrimage")
sourceFixture();NQuestieCustomQuestData.plainsrunningSources.items[920003]={name="Other",npcDrops={3057}};rejectSources("out-of-scope source")
sourceFixture();NQuestieCustomQuestData.plainsrunningSources.items[91002].npcDrops={999999};rejectSources("unresolved drop")
print("NQ_PLAINSRUNNING_SOURCE_ISOLATION_PASS checks="..(checks-before))


-- Actual compiler field codecs and production raw_assert stream, operating
-- on the admitted records rather than hand-constructed objective payloads.
fixture()
quests=load()
local modules={QuestieDB=db,QuestieStreamLib={GetStream=function(_,kind) assert(kind=="raw");return {} end},
    QuestieLib={},l10n=function(x) return x end}
QuestieLoader={
    CreateModule=function(_,name) local m={};modules[name]=m;return m end,
    ImportModule=function(_,name) return assert(modules[name],name) end,
}
QuestieCompat.WOW_PROJECT_ID=2
local function band(a,b)
    local result,place=0,1
    while a>0 and b>0 do
        if a%2==1 and b%2==1 then result=result+place end
        a,b,place=math.floor(a/2),math.floor(b/2),place*2
    end
    return result
end
bit={band=band,lshift=function(v,n) return v*2^n end,rshift=function(v,n) return math.floor(v/2^n) end}
tremove=table.remove
dofile("Database/questDB.lua")
dofile("Modules/QuestieStream.lua")
dofile("Database/compiler.lua")
local compiler=assert(modules.DBCompiler)
local function roundtrip(kind,value)
    local writer=modules.QuestieStreamLib:GetStream("raw_assert")
    compiler.writers[kind](writer,value)
    local bytes=writer:Save()
    local reader=modules.QuestieStreamLib:GetStream("raw_assert")
    reader:Load(bytes)
    local decoded=compiler.readers[kind](reader)
    assert(reader._pointer==#bytes+1,"incomplete codec read: "..kind)
    return decoded
end
local function same(a,b)
    if type(a)~=type(b) then
        -- The actual objective/questgiver codecs normalize empty slots to nil.
        return (a==nil and type(b)=="table" and next(b)==nil)
            or (b==nil and type(a)=="table" and next(a)==nil)
    end
    if type(a)~="table" then return a==b end
    for k,v in pairs(a) do if not same(v,b[k]) then return false end end
    for k,v in pairs(b) do if not same(a[k],v) then return false end end
    return true
end
local fields=0
for id in pairs(manifest.quests) do
    for key,value in pairs(quests[id]) do
        local name=assert(db.questKeysReversed[key])
        local kind=assert(db.questCompilerTypes[name])
        local decoded=roundtrip(kind,value)
        assert(same(value,decoded),"codec mismatch "..id.." "..name)
        fields=fields+1
    end
end
local decoded=roundtrip("objectives",quests[91003][Q.objectives])
assert(decoded[1]==nil and decoded[5][1][1][1]==7875 and decoded[5][1][2]==91002)
assert(decoded[5][2][1][1]==11823 and decoded[5][2][2]==91003)
assert(decoded[5][3][1][1]==10428 and decoded[5][3][2]==91004)
print("NQ_PLAINSRUNNING_REAL_CODEC_PASS quests=10 fields="..fields)

