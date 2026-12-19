local install=assert(loadfile("Modules/Libs/NQuestieProgressionEvents.lua"))()
local new=assert(loadfile("Modules/Libs/NQuestieProgressionService.lua"))()
local Wire=assert(loadfile("Modules/Libs/NQuestieProgressionWire.lua"))()
local checks=0
local function check(v,label) assert(v,label);checks=checks+1 end
local now,character,realm,rng=0,"Test","Realm",0
local frames,sent,notes={},{},{}
local api={
    GetTime=function() return now end,time=function() return 1797696000 end,
    random=function() rng=rng+1;return rng end,
    UnitName=function(unit) assert(unit=="player");return character end,
    GetRealmName=function() return realm end,
    SendAddonMessage=function(p,b,d,t) sent[#sent+1]={p,b,d,t} end,
    CreateFrame=function(kind)
        assert(kind=="Frame")
        local f={scripts={},events={}}
        function f:SetScript(k,v) self.scripts[k]=v end
        function f:RegisterEvent(e) self.events[e]=true end
        function f:UnregisterAllEvents() self.events={} end
        frames[#frames+1]=f;return f
    end
}
local owner={}
local public=install(owner,api,new,Wire)
check(install(owner,api,new,Wire)==public and #frames==1,"one event owner")
local f=frames[1]
local function event(e,...) f.scripts.OnEvent(f,e,...) end
local function tick(t) now=t;f.scripts.OnUpdate(f,0.25) end
local function reply(q,raw,eff)
    local token,id=q[2]:match("^Q\t([0-9a-f]+)\t(%d+)$")
    return "R\t"..token.."\t"..id.."\t"..q[4].."\t"..raw.."\t"..eff.."\t0\t1"
end
local function receive(q,raw,eff,sender,dist)
    event("CHAT_MSG_ADDON",q[1],reply(q,raw,eff),dist or "WHISPER",sender or q[4])
end
local cb=function(state,reason) notes[#notes+1]={state=state,reason=reason} end
check(public.RegisterListener(cb) and public.RegisterListener(cb),"listener dedupe")
check(not public.RegisterListener(false),"invalid listener")
public.RegisterListener(function() error("isolated callback") end)
tick(0);check(#sent==0 and not public.GetState(),"no send before world")
character=nil;event("PLAYER_ENTERING_WORLD")
check(#sent==0,"identity not ready")
character="Test";tick(1)
check(#sent==1 and sent[1][1]=="NQIP1" and sent[1][3]=="WHISPER" and sent[1][4]=="Test","one self query")
check(#sent[1][2]:match("^Q\t([0-9a-f]+)\t1$")==24,"24 hex session")
event("PLAYER_ENTERING_WORLD");tick(2)
check(#sent==1 and not public.GetState(),"no duplicate on world ready")
receive(sent[1],0,0,"Other");check(not public.GetState(),"foreign sender")
receive(sent[1],0,0,nil,"GUILD");check(not public.GetState(),"wrong distribution")
receive(sent[1],0,0);check(public.GetState().raw==0 and public.GetState().effective==0,"verified zero")
local state=public.GetState();state.raw=18
check(public.GetState().raw==0,"read only copy")
event("PLAYER_LEAVING_WORLD");check(not public.GetState(),"no state during loading")
tick(30);check(#sent==1,"no queries while loading")
receive(sent[1],7,7);check(not public.GetState(),"no replies while loading")
event("PLAYER_ENTERING_WORLD")
check(#sent==1 and public.GetState().raw==0,"retain same-session state across map transfer")
tick(181);check(#sent==1,"not early")
tick(182);check(#sent==2,"normal poll")
receive(sent[1],7,7);check(public.GetState().raw==0,"old response rejected")
receive(sent[2],13,12);check(public.GetState().effective==12,"new response")
realm="OtherRealm";receive(sent[2],18,18)
check(not public.GetState(),"realm change invalidates")
tick(183);check(#sent==3 and not public.GetState(),"new identity requests")
receive(sent[2],13,12);check(not public.GetState(),"old token rejected")
receive(sent[3],7,7);check(public.GetState().raw==7,"new identity accepted")
character="Other";tick(184);check(#sent==4 and sent[4][4]=="Other" and not public.GetState(),"character change")
receive(sent[3],7,7);check(not public.GetState(),"old character rejected")
receive(sent[4],0,0);check(public.GetState().raw==0,"new character zero")
tick(364);check(#sent==5,"normal recheck")
tick(374);check(#sent==5,"timeout without immediate retry")
tick(404);check(#sent==6,"retry after 30s")
tick(544);check(not public.GetState(),"expired state hidden")
local old=sent[6]
event("PLAYER_LOGOUT");check(not public.GetState() and next(f.events)==nil and not f.scripts.OnUpdate and not f.scripts.OnEvent,"logout teardown")
local p2=install({},api,new,Wire);local f2=frames[2]
f2.scripts.OnEvent(f2,"PLAYER_ENTERING_WORLD")
check(#sent==7 and not p2.GetState(),"reload starts new owner")
f2.scripts.OnEvent(f2,"CHAT_MSG_ADDON",old[1],reply(old,7,7),"WHISPER",old[4])
check(not p2.GetState(),"pre-reload token rejected")
f2.scripts.OnEvent(f2,"CHAT_MSG_ADDON",sent[7][1],reply(sent[7],0,0),"WHISPER",sent[7][4])
check(p2.GetState().raw==0,"post-reload response")
check(#notes>0,"listeners notified")
print("STAGE4_EVENT_OWNER_PASS checks="..checks)
