local Wire=assert(loadfile("Modules/Libs/NQuestieProgressionWire.lua"))()
local new=assert(loadfile("Modules/Libs/NQuestieProgressionService.lua"))()
local factory=assert(loadfile("Modules/Libs/NQuestieProgressionEligibility.lua"))()
local rows=assert(loadfile("Modules/Libs/NQuestieProgressionCompoundAV.lua"))()
local e=assert(factory(rows))
local n=0
local function check(v,m) assert(v,m);n=n+1 end
local token="0123456789abcdef01234567"
local binding={session=token,character="Test",realm="Realm"}
local now,req,notices=0,nil,0
local service=new(function() return now end,function(q) req=q;return true end,"compound")
service.RegisterListener(function() notices=notices+1 end)
service.Start("Test","Realm",token);service.Tick()
local p,b=Wire.Encode(req)
check(p=="NQIP1" and b=="Q3\t"..token.."\t1","optional extended query")
local function decode(kind,mask)
    return Wire.Decode(p,kind.."\t"..token.."\t"..req.request.."\tTest\t6\t6\t0\t1\t"..mask,
        "WHISPER","Test",binding,"Test","Realm")
end
check(not service.Receive(decode("R2","16"),true),"reject legacy reply to Q3")
for _,mask in ipairs({"","00","-1","1048576","1.5","1\t2","99999999"}) do check(not decode("R3",mask),"malformed extended mask") end
check(not decode("R2","262144"),"Q2 limit unchanged")
check(service.Receive(decode("R3","0"),true),"verified zero")
check(service.GetState().compoundMask==0,"zero not missing")
for _,progress in ipairs({0,16}) do
    for av=0,3 do
        now=now+180;service.Tick()
        check(service.Receive(decode("R3",tostring(progress+av*262144)),true),"fresh exact reply")
        local state=service.GetState()
        check(state.rewardMask==progress and state.compoundMask==av,"separate masks")
        check(e.Evaluate(8271,state)==(progress==16 and av%2==0 and "not-blocked" or "locked"),"stormpike truth table")
        check(e.Evaluate(8272,state)==(progress==16 and math.floor(av/2)==0 and "not-blocked" or "locked"),"frostwolf truth table")
    end
end
check(notices==9,"session and changed evidence notifications")
local state=service.GetState()
state.compoundMask=nil
check(e.Evaluate(8271,state)=="unknown","Q2 not sufficient")
check(e.Evaluate(8271,state,true,false)=="protected","accepted")
check(e.Evaluate(8272,state,false,true)=="protected","history")
check(e.Evaluate(1207,state)=="unknown","unclassified")
state.compoundMask=0
check(service.GetState().compoundMask==3,"copy isolation")
for _,av in ipairs({-1,4,1.5,"0",0/0}) do
    state.compoundMask=av;check(e.Evaluate(8271,state)=="unknown","invalid ordinary evidence")
end
local bad={quest=8271,kind="av-compound",rewardQuest=66005,excludeQuest=7181,reviewed=true,source="test"}
check(not factory({bad}),"wrong faction flag refused")
bad.excludeQuest=7202;bad.rewardQuest=66008
check(not factory({bad}),"wrong progression flag refused")
local q2=new(function() return now end,function(q) req=q;return true end,true)
q2.Start("Test","Realm",token);q2.Tick()
check(select(2,Wire.Encode(req)):sub(1,3)=="Q2\t","existing client request")
check(not q2.Receive(decode("R3","16"),true),"Q2 refuses Q3 downgrade or upgrade")
check(q2.Receive(decode("R2","16"),true),"Q2 remains compatible")
check(e.Evaluate(8271,q2.GetState())=="unknown","no compound evidence in Q2")
local f=assert(io.open("Questie-335.toc","r"));local toc=f:read("*a");f:close()
check(toc:find("NQuestieProgressionCompoundAV.lua",1,true),"approved compound catalogue loaded")
print("STAGE4_COMPOUND_AV_PASS checks="..n)
