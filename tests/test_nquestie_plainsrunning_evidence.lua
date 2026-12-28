local manifest=dofile("Compat/NQuestiePlainsrunningSourceManifest.lua")
local new=dofile("Modules/Libs/NQuestiePlainsrunningEvidence.lua")
local policy=dofile("Modules/Libs/NQuestiePlainsrunningPolicy.lua")(manifest)
local count=0
local function eq(a,b) count=count+1;assert(a==b,tostring(a).." ~= "..tostring(b)) end
local guid="character-a"
local rows={{header=true,title="Plainsrunning"},{id=91003,title="Beyond the Plains",status=nil,
    objectives={{"Hadoken","monster",false},{"Vark","monster",true},{"Motega","monster",false}}}}
local rewards={[91000]=true,[91001]=true,[91002]=true}
local total=1
local api={
    UnitGUID=function() return guid end,
    UnitRace=function() return "Tauren","Tauren" end,
    UnitLevel=function() return 40 end,
    GetNumQuestLogEntries=function() return #rows,total end,
    GetQuestLogTitle=function(i)
        local r=rows[i];return r.title,40,nil,nil,r.header,nil,r.status,nil,r.id
    end,
    GetNumQuestLeaderBoards=function(i) return #(rows[i].objectives or {}) end,
    GetQuestLogLeaderBoard=function(j,i) return unpack(rows[i].objectives[j]) end,
    GetQuestsCompleted=function(out) for id,v in pairs(rewards) do out[id]=v end end,
}
local adapter=new(api,manifest)
eq(adapter.Read(),nil)
eq(adapter.BeginSession(),true)
local s=adapter.Read()
eq(s.raceMask,32);eq(s.level,40)
eq(s.accepted[91003],true);eq(s.activeOrComplete[91003],true)
eq(s.accepted[91004],false);eq(s.rewarded[91000],nil)
eq(s.nativeOffers[91004],nil)
eq(policy.InteractionNpc(91003,1,s),7875)
eq(policy.InteractionNpc(91003,2,s),nil)
eq(adapter.OnRewardQueryComplete(),true)
s=adapter.Read();eq(s.rewarded[91000],true);eq(s.rewarded[91004],false)
eq(policy.Evaluate(91004,s),"locked")
rows[2].status=-1;s=adapter.Read()
eq(s.activeOrComplete[91003],false);eq(s.accepted[91003],true)
rows[2].status=1;s=adapter.Read()
eq(s.objectiveComplete[91003][1],true)
rows[2].status=nil;rows[2].objectives[1][3]=nil
s=adapter.Read();eq(s.objectiveComplete[91003][1],nil)
rows[2].objectives[1][3]=false
table.remove(rows[2].objectives,3)
s=adapter.Read();eq(s.objectiveComplete[91003],nil)
total=2;eq(adapter.Read(),nil);total=1
adapter.InvalidateRewards();eq(adapter.Read().rewarded[91000],nil)
eq(adapter.OnRewardQueryComplete(),true)
guid="character-b";eq(adapter.Read(),nil);eq(adapter.OnRewardQueryComplete(),false)
eq(adapter.BeginSession(),true);eq(adapter.Read().rewarded[91000],nil)
rewards[91004]="unknown";eq(adapter.OnRewardQueryComplete(),false)
eq(adapter.Read().rewarded[91000],nil)
rewards[91004]=nil;eq(adapter.OnRewardQueryComplete(),true)
adapter.Reset();eq(adapter.Read(),nil)
print("NQ_PLAINSRUNNING_NATIVE_EVIDENCE_PASS checks="..count)


-- Exercise the actual runtime bridge with a disposable event/timer fixture.
local before=count
local runtimeNew=dofile("Modules/Libs/NQuestiePlainsrunningRuntime.lua")
guid="character-c";total=1
rows[2].objectives={{"Hadoken","monster",false},{"Vark","monster",true},{"Motega","monster",false}}
local timers,queries,refreshes,suggestions={},0,0,0
local predicate
api.QueryQuestsCompleted=function() queries=queries+1 end
api.After=function(delay,fn) timers[#timers+1]={delay=delay,fn=fn} end
local ready=false
local runtime=runtimeNew(api,adapter,policy,{
    SetPlainsrunningOfferPredicate=function(fn) predicate=fn;return true end,
    RefreshProgressionOffers=function() refreshes=refreshes+1;return true end,
},{RefreshProgressionSuggestions=function() suggestions=suggestions+1 end},function() return ready end)
eq(runtime.Install(),true);eq(runtime.Install(),true)
eq(predicate(91000),"locked")
runtime.OnEvent("QUEST_QUERY_COMPLETE");eq(queries,0)
runtime.OnEvent("PLAYER_ENTERING_WORLD");eq(queries,1)
eq(predicate(91001),"locked");eq(#timers,1)
runtime.OnEvent("QUEST_QUERY_COMPLETE")
eq(predicate(91003),"protected");eq(predicate(91004),"locked")
eq(runtime.InteractionNpc(91003,1),7875)
eq(#timers,1)
timers[1].fn();eq(refreshes,0);eq(timers[2].delay,2)
ready=true;timers[2].fn();eq(refreshes,1);eq(suggestions,1)
runtime.OnEvent("QUEST_LOG_UPDATE");eq(queries,1)
table.remove(rows,2);total=0
runtime.OnEvent("QUEST_LOG_UPDATE");eq(queries,2)
eq(predicate(91003),"locked")
rewards[91003]=true
runtime.OnEvent("QUEST_QUERY_COMPLETE");eq(predicate(91003),"protected")
local stale=timers[#timers]
runtime.OnEvent("PLAYER_LEAVING_WORLD");eq(predicate(91003),"locked")
stale.fn();eq(refreshes,1)
runtime.OnEvent("PLAYER_ENTERING_WORLD");eq(queries,3)
runtime.OnEvent("PLAYER_LOGOUT");eq(predicate(91003),"locked")
runtime.OnEvent("PLAYER_ENTERING_WORLD");eq(queries,3)
print("NQ_PLAINSRUNNING_RUNTIME_BRIDGE_PASS checks="..(count-before))
