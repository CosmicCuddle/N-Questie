-- Synthetic generated source data through the real loader and binary codec.
-- Supplemental test only: not a full world compilation or native gameplay.
if not unpack then unpack=table.unpack end
tremove=table.remove
local function band(a,b)
    local v,p=0,1
    while a>0 and b>0 do
        if a%2==1 and b%2==1 then v=v+p end
        a,b,p=math.floor(a/2),math.floor(b/2),p*2
    end
    return v
end
bit={band=band,lshift=function(v,n)return v*2^n end,rshift=function(v,n)return math.floor(v/2^n) end}
local modules,callbacks={},{}
QuestieLoader={
    CreateModule=function(_,n) modules[n]=modules[n] or {};return modules[n] end,
    ImportModule=function(_,n) modules[n]=modules[n] or {};return modules[n] end
}
QuestieCompat={Is335=true,WOW_PROJECT_ID=2,RegisterCorrection=function(k,f) callbacks[k]=f end}
Questie={db={profile={debugEnabled=true},global={}},IsSoD=false,IsTBC=false,IsWotlk=true,
    DEBUG_INFO="INFO",Debug=function() end,
    Error=function(_,...)error(tostring((...)),0)end,
    Warning=function(_,...)error(tostring((...)),0)end}
for _,path in ipairs({"Modules/QuestieStream.lua","Database/questDB.lua","Database/npcDB.lua",
    "Database/objectDB.lua","Database/itemDB.lua","Database/compiler.lua"}) do
    assert(loadfile(path))()
end
local db=assert(modules.QuestieDB)
local compiler=assert(modules.DBCompiler)
local Q,N,O,I=db.questKeys,db.npcKeys,db.objectKeys,db.itemKeys
local NPC,ITEM,OWNER,QUEST,OBJECT=930001,930002,930003,930004,930005
db.questData={[437]={[Q.name]="Existing quest"}}
db.npcData={[OWNER]={[N.name]="Existing loot owner",[N.questStarts]={437}}}
db.objectData={[OBJECT]={[O.name]="Existing chest"}}
db.itemData={}
assert(loadfile(assert(arg[1])))()
assert(loadfile("Compat/NQuestieCustomQuestLoader.lua"))()
local quests=assert(callbacks.questData)()
local npcs=assert(callbacks.npcData)()
local objects=assert(callbacks.objectData)()
assert(quests[QUEST],"generated quest refused")
assert(db.npcData[NPC] and db.itemData[ITEM],"generated source refused")
assert(db.npcData[OWNER][N.name]=="Existing loot owner" and #db.npcData[OWNER][N.questStarts]==1)
assert(db.objectData[OBJECT][O.name]=="Existing chest")
assert(npcs[OWNER]==nil and objects[OBJECT]==nil,"inherited loot owners were changed")
local function merge(raw,updates)
    for id,fields in pairs(updates) do
        local entry=raw[id] or {};raw[id]=entry
        for k,v in pairs(fields) do entry[k]=v end
    end
end
merge(db.questData,quests);merge(db.npcData,npcs);merge(db.objectData,objects)
local function reopen(kind)
    local types,order,keys=db[kind.."CompilerTypes"],db[kind.."CompilerOrder"],db[kind.."Keys"]
    local binary,pointers=compiler:CompileTable(db[kind.."Data"],types,order,keys)
    local co=coroutine.create(function()return compiler:GetDBHandle(binary,pointers,compiler:BuildSkipMap(types,order))end)
    for _=1,10000 do
        local ok,value=coroutine.resume(co);assert(ok,value)
        if coroutine.status(co)=="dead" then return assert(value) end
    end
    error("compiler handle timed out")
end
local q,n,o,i=reopen("quest"),reopen("npc"),reopen("object"),reopen("item")
assert(q.QuerySingle(QUEST,"objectives")[3][1][1]==ITEM)
assert(q.QuerySingle(QUEST,"startedBy")[1][1]==NPC)
assert(q.QuerySingle(QUEST,"finishedBy")[1][1]==NPC)
assert(q.QuerySingle(437,"name")=="Existing quest")
assert(n.QuerySingle(NPC,"name")=="Synthetic guide")
assert(n.QuerySingle(NPC,"minLevel")==10 and n.QuerySingle(NPC,"maxLevel")==12)
assert(n.QuerySingle(NPC,"rank")==0 and n.QuerySingle(NPC,"factionID")==35 and n.QuerySingle(NPC,"npcFlags")==2)
assert(n.QuerySingle(NPC,"zoneID")==1519)
local points=n.QuerySingle(NPC,"spawns")[1519]
assert(#points==1 and math.abs(points[1][1]-60)<0.05 and math.abs(points[1][2]-40)<0.05,"compiled coordinates differ")
assert(n.QuerySingle(NPC,"questStarts")[1]==QUEST and n.QuerySingle(NPC,"questEnds")[1]==QUEST)
assert(i.QuerySingle(ITEM,"name")=="Synthetic document")
assert(i.QuerySingle(ITEM,"class")==12 and i.QuerySingle(ITEM,"subClass")==0)
local nd,od=i.QuerySingle(ITEM,"npcDrops"),i.QuerySingle(ITEM,"objectDrops")
assert(#nd==1 and nd[1]==OWNER and #od==1 and od[1]==OBJECT)
assert(n.QuerySingle(OWNER,"questStarts")[1]==437 and o.QuerySingle(OBJECT,"name")=="Existing chest")
print("NQ_MANAGER_GENERATED_SOURCE_LOADER_COMPILER_PASS npcs=1 items=1 directOwners=1 referenceOwners=1")
