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
