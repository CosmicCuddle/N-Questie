local factory=assert(loadfile("Modules/Libs/NQuestieProgressionEligibility.lua"))()
local rows=assert(loadfile("Modules/Libs/NQuestieProgressionRewardBatch02.lua"))()
local pilot=assert(loadfile("Modules/Libs/NQuestieProgressionRewardPilot.lua"))()
local n=0
local function check(v,m) assert(v,m);n=n+1 end
local expected={[11451]=66008,[11481]=66012,[11482]=66012,[9681]=66012,[9684]=66012,
    [9189]=66008,[9425]=66008,[9601]=66008,[7161]=-66008,[7162]=-66008,[7163]=-66008,
    [7164]=-66008,[7165]=-66008,[7166]=-66008,[7181]=-66005,[7202]=-66005}
check(#rows==16 and #pilot==12,"exact batch sizes")
local e=assert(factory(rows))
local old=assert(factory(pilot))
local state={raw=18,effective=1,limit=1,enabled=true,age=0,rewardMask=0}
for _,row in ipairs(rows) do
    local v=expected[row.quest]
    check(v and math.abs(v)==row.rewardQuest and row.kind==(v>0 and "rewarded" or "not-rewarded"),"exact mapping")
    expected[row.quest]=nil
    state.rewardMask=0
    check(e.Evaluate(row.quest,state)==(v>0 and "locked" or "not-blocked"),"zero mask is known")
    state.rewardMask=2^(row.rewardQuest-66001)
    check(e.Evaluate(row.quest,state)==(v>0 and "not-blocked" or "locked"),"exact bit despite cap/effective")
    state.rewardMask=262143-state.rewardMask
    check(e.Evaluate(row.quest,state)==(v>0 and "locked" or "not-blocked"),"other flags cannot substitute")
    state.rewardMask=nil
    check(e.Evaluate(row.quest,state)=="unknown","missing evidence not zero")
    state.rewardMask=0
    check(e.Evaluate(row.quest,state,true,false)=="protected","accepted")
    check(e.Evaluate(row.quest,state,false,true)=="protected","history")
    state.enabled=false
    check(e.Evaluate(row.quest,state)=="unknown","disabled")
    state.enabled=true
    state.age=360
    check(e.Evaluate(row.quest,state)=="unknown","expired")
    state.age=0
    check(old.Evaluate(row.quest,state)=="unknown","active pilot unchanged")
end
check(not next(expected),"no missing mapping")
for _,id in ipairs({8271,8272,10445,9260,9261,9262,9263,9264,9265,7401,7402,
    7421,7422,7423,7424,7425,7426,7427,7428,7381,7382,109681,109684,5065,11130,1207}) do
    check(e.Evaluate(id,state)=="unknown","held and unrelated excluded")
end
for _,mask in ipairs({-1,262144,1.5,"0",math.huge,0/0}) do
    state.rewardMask=mask
    check(e.Evaluate(7161,state)=="unknown","invalid mask")
end
for _,reward in ipairs({66000,66019,7202,1.5,"66008"}) do
    check(not factory({{quest=7161,kind="not-rewarded",rewardQuest=reward,reviewed=true,source="test"}}),"invalid rule")
end
local f=assert(io.open("Questie-335.toc","r"))
local toc=f:read("*a");f:close()
check(toc:find("NQuestieProgressionRewardBatch02.lua",1,true),"approved batch loaded")
print("STAGE4_REWARD_BATCH02_PASS checks="..n)
