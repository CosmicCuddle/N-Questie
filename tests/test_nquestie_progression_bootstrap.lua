local checks=0
local function check(v,label) assert(v,label);checks=checks+1 end
local toc=assert(io.open("Questie-335.toc")):read("*a")
local ordered={"NQuestieProgressionService.lua","NQuestieProgressionWire.lua",
    "NQuestieProgressionEvents.lua","NQuestieProgressionBootstrap.lua"}
local last=0
for _,name in ipairs(ordered) do
    local pos=toc:find("Modules\\Libs\\"..name,1,true)
    check(pos and pos>last,"correct TOC order "..name);last=pos
end
local now=1
local frames,sent={},{}
GetTime=function() return now end
time=function() return 1797696000 end
UnitName=function() return "Test" end
GetRealmName=function() return "Realm" end
SendAddonMessage=function(...) sent[#sent+1]={...} end
CreateFrame=function(kind)
    assert(kind=="Frame")
    local f={events={},scripts={}}
    function f:RegisterEvent(e) self.events[e]=true end
    function f:SetScript(k,v) self.scripts[k]=v end
    function f:UnregisterAllEvents() self.events={} end
    frames[#frames+1]=f;return f
end
local function loadFactories()
    assert(loadfile("Modules/Libs/QuestieLoader.lua"))()
    for i=1,3 do assert(loadfile("Modules/Libs/"..ordered[i]))() end
end
local function boot()
    assert(loadfile("Modules/Libs/"..ordered[4]))()
    return QuestieLoader:ImportModule("NQuestieProgression")
end
loadFactories();QuestieCompat={Is335=false}
local unsupported=boot()
check(#frames==0 and unsupported.GetState()==nil,"other clients inert")
check(not unsupported.RegisterListener(function() end),"no listener when unsupported")
loadFactories();QuestieCompat={Is335=true}
local send=SendAddonMessage;SendAddonMessage=nil
local missing=boot()
check(#frames==0 and missing.GetState()==nil,"missing legacy API inert")
SendAddonMessage=send;loadFactories()
local service=boot()
check(service.version==1 and #frames==1,"runtime bootstrap")
check(boot()==service and #frames==1,"duplicate load no extra frame")
check(not service.GetState() and #sent==0,"unknown before world")
local notices=0
check(service.RegisterListener(function() notices=notices+1 end),"shared listener")
local f=frames[1];f.scripts.OnEvent(f,"PLAYER_ENTERING_WORLD")
check(#sent==1 and sent[1][1]=="NQIP1" and sent[1][3]=="WHISPER","actual legacy self query")
local p,b,d,s=unpack(sent[1])
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,b,d,s)
check(not service.GetState(),"disabled server echo not authority")
local token,id=b:match("^Q3\t([0-9a-f]+)\t(%d+)$")
local response="R3\t"..token.."\t"..id.."\tTest\t0\t0\t0\t1\t0"
local legacy="R2\t"..token.."\t"..id.."\tTest\t0\t0\t0\t1\t0"
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,legacy,d,s)
check(not service.GetState(),"Q2 cannot satisfy Q3 bootstrap")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,response,d,"Other")
check(not service.GetState(),"foreign rejected")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,response,d,s)
check(service.GetState().raw==0 and service.GetState().enabled and service.GetState().rewardMask==0 and service.GetState().compoundMask==0,"actual shared verified zero")
check(notices==2,"session and verification notices")
local state=service.GetState();state.raw=18
check(service.GetState().raw==0,"no mutable shared state")
check(service.Send==nil and service.Receive==nil and service.Start==nil,"no public mutation methods")
local hint="H\t"..token.."\tTest"
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,hint,d,"Other")
check(service.GetState().raw==0,"foreign hint ignored")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,"H\t"..string.rep("a",24).."\tTest",d,s)
check(service.GetState().raw==0,"old session hint ignored")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,hint.."\t18",d,s)
check(service.GetState().raw==0,"hint carrying stage rejected")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,hint,d,s)
check(service.GetState()==nil,"valid hint invalidates, not authority")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,hint,d,s)
f.scripts.OnUpdate(f,0.25)
check(#sent==1,"coalesced and rate limited")
now=3;f.scripts.OnUpdate(f,0.25)
check(#sent==2 and sent[2][2]:match("\t2$"),"one correlated refresh")
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,response,d,s)
check(service.GetState()==nil,"prior response cannot restore old state")
local fresh="R3\t"..token.."\t2\tTest\t13\t12\t7\t1\t262180"
f.scripts.OnEvent(f,"CHAT_MSG_ADDON",p,fresh,d,s)
check(service.GetState().effective==12 and service.GetState().rewardMask==36 and service.GetState().compoundMask==1,"new verified state after hint")
f.scripts.OnEvent(f,"PLAYER_LOGOUT")
check(not service.GetState() and next(f.events)==nil,"teardown")
print("STAGE4_BOOTSTRAP_PASS checks="..checks)
