local Wire=assert(loadfile("Modules/Libs/NQuestieProgressionWire.lua"))()
local new=assert(loadfile("Modules/Libs/NQuestieProgressionService.lua"))()
local factory=assert(loadfile("Modules/Libs/NQuestieProgressionEligibility.lua"))()
local rows=assert(loadfile("Modules/Libs/NQuestieProgressionRewardPilot.lua"))()
local e=assert(factory(rows))
local n=0
local function check(v,m) assert(v,m);n=n+1 end
local token="0123456789abcdef01234567"
local binding={session=token,character="Test",realm="Realm"}
local now,req,notices=0,nil,0
local service=new(function() return now end,function(q) req=q;return true end,true)
service.RegisterListener(function() notices=notices+1 end)
service.Start("Test","Realm",token);service.Tick()
local p,b=Wire.Encode(req)
check(p=="NQIP1" and b=="Q2\t"..token.."\t1","exact extended query")
local function decode(mask)
    return Wire.Decode(p,"R2\t"..token.."\t"..req.request.."\tTest\t6\t6\t0\t1\t"..mask,
        "WHISPER","Test",binding,"Test","Realm")
end
local old=Wire.Decode(p,"R\t"..token.."\t1\tTest\t6\t6\t0\t1","WHISPER","Test",binding,"Test","Realm")
check(old and not service.Receive(old,true),"legacy response cannot verify extended query")
for _,mask in ipairs({"","00","-1","262144","1.5","1\t2","9999999"}) do check(not decode(mask),"malformed mask") end
check(service.Receive(decode("0"),true) and service.GetState().rewardMask==0,"verified zero, not unknown")
check(#rows==12,"twelve source candidates")
for _,r in ipairs(rows) do
    check(e.Evaluate(r.quest,service.GetState())=="locked","exact missing reward, not raw stage")
end
now=180;service.Tick()
check(service.Receive(decode("36"),true) and notices==3,"same stage reward-only change")
local state=service.GetState()
for _,r in ipairs(rows) do
    check(e.Evaluate(r.quest,state)==(r.rewardQuest==66005 and "locked" or "not-blocked"),"exact individual reward")
end
state.limit=1;state.effective=1
check(e.Evaluate(8320,state)=="not-blocked","SQL reward condition independent of cap/effective")
state.rewardMask=nil
check(e.Evaluate(8320,state)=="unknown","legacy missing evidence distinct from zero")
check(e.Evaluate(8320,state,true,false)=="protected","accepted protected")
check(e.Evaluate(9221,state,false,true)=="protected","history protected")
check(e.Evaluate(1207,service.GetState())=="unknown","unclassified pilot unchanged")
state=service.GetState();state.rewardMask=0
check(service.GetState().rewardMask==36,"copy isolation")
now=360;service.Tick();check(service.Receive(decode("262143"),true),"maximum mask")
check(e.Evaluate(9415,service.GetState())=="not-blocked","all rewards")
now=720;check(e.Evaluate(9415,service.GetState())=="unknown","expired evidence")
print("STAGE4_REWARD_PILOT_PASS checks="..n)
