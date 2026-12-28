-- Direct exercise of the actual quest renderer with stub NPC data.
dofile("Modules/Libs/QuestieLoader.lua")
QuestieCompat={Is335=true,IsQuestFlaggedCompleted=function() end,HBD={},C_Timer={}}
Questie={ICON_TYPE_TALK=5,db={profile={}},Debug=function() end}
local db=QuestieLoader:ImportModule("QuestieDB")
local npcRows={[5769]={name="Fixture Hamuul",spawns={[1638]={{10,20}}}},
    [3057]={name="Fixture Cairne",spawns={[1638]={{30,40}}}}}
db.QueryNPCSingle=function(id,key) return npcRows[id] and npcRows[id][key] end
local corrections=QuestieLoader:ImportModule("QuestieCorrections")
corrections.questNPCBlacklist={}
dofile("Modules/Quest/QuestieQuest.lua")
local quest=QuestieLoader:ImportModule("QuestieQuest")
local route=quest.private.PlainsrunningSpawnList
local count=0
local function check(value,label) assert(value,label);count=count+1 end
local function data(root,npc) return {Type="killcredit",RootId=root,IdList={npc}} end
local first,second=data(91005,5769),data(91006,3057)
local q={Id=91007}
local function get(index,record)
    return route(q,{Index=index},record)
end
local spawns,handled=get(1,first)
check(handled and next(spawns)==nil,"no resolver no false kill markers")
local manifest=dofile("Compat/NQuestiePlainsrunningSourceManifest.lua")
local policy=dofile("Modules/Libs/NQuestiePlainsrunningPolicy.lua")(manifest)
local state={accepted={[91007]=true},objectiveComplete={[91007]={false,false}}}
check(quest.SetPlainsrunningInteractionResolver(function(id,index) return policy.InteractionNpc(id,index,state) end),"install scoped route")
spawns,handled=get(1,first)
check(handled and spawns[5769] and spawns[5769].Icon==5 and not spawns[5769].Hostile,"neutral Hamuul marker")
check(not spawns[91005] and next(spawns[5769].Waypoints)==nil,"no credit NPC or hostile waypoints")
spawns,handled=get(2,second)
check(handled and next(spawns)==nil,"Cairne withheld")
state.objectiveComplete[91007][1]=true
spawns=get(1,first);check(next(spawns)==nil,"completed marker withheld")
spawns=get(2,second);check(spawns[3057]~=nil,"Cairne after Hamuul")
spawns=get(2,data(91006,91006));check(next(spawns)==nil,"wrong target refused")
spawns=get(2,data(91005,3057));check(next(spawns)==nil,"wrong root refused")
corrections.questNPCBlacklist[3057]=true
spawns=get(2,second);check(next(spawns)==nil,"blacklist respected")
corrections.questNPCBlacklist[3057]=nil
npcRows[3057].spawns=nil
spawns=get(2,second);check(next(spawns)==nil,"missing spawns not fabricated")
npcRows[3057].spawns={[1638]={{30,40}}}
local unloaded=0
local objective={Index=2,Update=function() end,spawnList={[3057]={}},
    AlreadySpawned={[3057]={mapRefs={{Unload=function() unloaded=unloaded+1 end}},
        minimapRefs={{Unload=function() unloaded=unloaded+1 end}}}}}
state.objectiveComplete[91007][1]=false
q.ObjectiveData={[2]=second}
quest:PopulateObjective(q,2,objective,false)
check(unloaded==2 and next(objective.spawnList)==nil,"previous map and minimap markers removed")
spawns,handled=route({Id=1207},{Index=1},first)
check(spawns==nil and not handled,"unrelated quest uses ordinary renderer")
QuestieCompat.Is335=false
check(not quest.SetPlainsrunningInteractionResolver(function() return 3057 end),"other client cannot install")
spawns,handled=get(1,first)
check(spawns==nil and not handled,"other client unchanged")
print("NQ_PLAINSRUNNING_INTERACTION_RENDERER_PASS checks="..count)
