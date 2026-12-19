-- Execute the actual isolated state machine under Lua 5.1.
local new=assert(loadfile("Modules/Libs/NQuestieProgressionService.lua"))()
local now,requests,events=0,{},{}
local mode="ok"
local s=new(function() return now end,function(q)
    requests[#requests+1]=q
    if mode=="error" then error("synthetic transport failure") end
    return mode=="ok"
end)
local n=0
local function check(v,msg) assert(v,msg);n=n+1 end
local function at(t) now=t;s.Tick() end
local function reply(raw,effective,limit,enabled,override)
    local q=requests[#requests]
    local m={version=q.version,character=q.character,realm=q.realm,session=q.session,request=q.request,
        raw=raw,effective=effective,limit=limit,enabled=enabled}
    for k,v in pairs(override or {}) do m[k]=v end
    return m
end
local function hint() return {version=1,character="Test",realm="Realm",session="A"} end
local listener=function(v,reason) events[#events+1]={v=v,reason=reason};if v then v.raw=999 end end
check(s.RegisterListener(listener) and s.RegisterListener(listener),"listener registration")
check(s.RegisterListener(function() error("synthetic listener") end),"isolated listener")
check(not s.RegisterListener(false),"bad callback")
at(0);check(#requests==0 and s.GetState()==nil,"inactive")
check(not s.Start("","Realm","A"),"invalid identity")
check(s.Start("Test","Realm","A") and s.GetState()==nil,"unknown at login")
check(not s.Start("Test","Realm","A"),"duplicate world entry")
at(0);at(1);check(#requests==1 and s.GetStatus().pending,"one pending")
for _,v in ipairs({{version=2},{character="Other"},{realm="Other"},{session="old"},{request=999},{raw=19},{effective=1},{limit=-1},{enabled=1},{raw=0.5}}) do
    check(not s.Receive(reply(0,0,0,true,v),true),"reject malformed/foreign response")
end
check(not s.Receive(reply(0,0,0,true),false),"reject untrusted origin")
check(s.Receive(reply(0,0,0,true),true),"verified stage zero")
check(s.GetState().raw==0 and s.GetState().effective==0,"zero distinct from nil; copy isolation")
check(#events==2,"one session and one verified notification")
at(180);check(#requests==1,"no early poll")
at(181);check(#requests==2,"180-second interval")
check(s.Receive(reply(0,0,0,true),true) and #events==2,"unchanged freshness no refresh")
at(361);check(#requests==3,"next poll")
local old=reply(2,2,0,true)
at(371);check(s.GetStatus().failures==1 and s.GetState()~=nil,"10-second timeout, fresh cache retained")
check(not s.Receive(old,true),"late reply rejected")
at(400);check(#requests==3,"30-second retry not early")
at(401);check(#requests==4,"30-second retry")
check(not s.Receive(old,true),"old request while retry pending")
at(411);at(470);check(#requests==4,"60-second retry not early")
at(471);check(#requests==5,"60-second retry")
at(481);at(660);check(#requests==5,"180-second retry not early")
at(661);check(#requests==6,"180-second retry")
at(541+121);check(s.GetState()==nil and events[#events].reason=="expired","360-second expiry")
check(s.Receive(reply(13,12,7,true),true),"recover with distinct raw/effective/limit")
check(s.GetState().raw==13 and s.GetState().effective==12 and s.GetState().limit==7 and s.GetStatus().failures==0,"recovery resets backoff")
check(not s.Hint(hint(),false),"foreign hint")
check(s.Hint(hint(),true) and s.GetState()==nil and events[#events].reason=="hint","hint invalidates old state")
at(663);check(#requests==7,"prompt poll")
check(s.Hint(hint(),true) and s.Hint(hint(),true),"coalesce pending hints")
check(not s.Receive(reply(14,12,7,true),true),"discard possibly obsolete reply")
at(663);check(#requests==7,"rate limit after dirty reply")
at(665);check(#requests==8,"one follow-up")
check(s.Receive(reply(12,12,7,false),true) and not s.GetState().enabled,"decrease and enabled change")
local stale=reply(12,12,7,false)
check(s.Start("Other","Realm","B") and s.GetState()==nil,"character switch invalidates")
at(666);check(not s.Receive(stale,true),"prior session rejected")
check(s.Receive(reply(3,3,0,true),true),"new character")
s.Stop();at(1000);check(s.GetState()==nil and not s.GetStatus().active,"logout clears state")
local count=#requests
mode="error";check(s.Start("Test","Realm","C"),"fresh session")
at(1001);check(#requests==count+1 and s.GetStatus().failures==1,"send exception backoff")
mode="ok";at(1031);check(s.Receive(reply(1,1,0,true),true),"send recovery")
-- Getter must not expose expired state even if the event driver has not ticked.
now=1391;check(s.GetState()==nil,"getter freshness without tick")
print("STAGE4_SERVICE_PASS checks="..n)
