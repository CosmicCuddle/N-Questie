local new=assert(loadfile("Modules/Libs/NQuestieProgressionRefresh.lua"))()
local evaluator=assert(loadfile("Modules/Libs/NQuestieProgressionEligibility.lua"))()
local candidate=assert(evaluator({{quest=2000000001,kind="passed",stage=2,source="synthetic",reviewed=true}}))
local tasks,listener,predicate={},nil,nil
local state,ready,allow=nil,false,false
local maps,uis=0,0
local service={GetState=function() return state end,RegisterListener=function(fn) listener=fn;return true end}
local offers={
    SetProgressionOfferPredicate=function(fn) predicate=fn;return true end,
    RefreshProgressionOffers=function() if not allow then return false end;maps=maps+1;return true end
}
local journey={RefreshProgressionSuggestions=function() uis=uis+1 end}
local owner=new(service,offers,journey,function(delay,fn) tasks[#tasks+1]={delay,fn} end,function() return ready end)
local checks=0
local function check(v,msg) assert(v,msg);checks=checks+1 end
local function run() local t=table.remove(tasks,1);assert(t);t[2]() end
local function stage(n) return {raw=n,effective=n,limit=0,enabled=true,age=0,character="Test",realm="Realm"} end
check(not listener and not predicate and #tasks==0,"dormant")
check(not owner.Install({}),"reject malformed evaluator")
check(owner.Install(candidate) and listener and predicate and #tasks==1,"explicit install")
check(not owner.Install(candidate),"one owner")
check(predicate(2000000001)=="unknown","unknown not a lock")
run();check(#tasks==1 and tasks[1][1]==2 and maps==0,"defer before ready")
ready=true;run();check(#tasks==1 and maps==0,"defer busy map")
state=stage(0);listener(state,"verified")
check(predicate(2000000001)=="locked" and #tasks==1,"fresh predicate coalesces")
allow=true;run();check(maps==1 and uis==1 and #tasks==0,"one refresh")
listener(state,"verified");check(#tasks==0,"same state ignored")
state=stage(2);listener(state,"verified");listener(state,"verified")
check(predicate(2000000001)=="not-blocked" and #tasks==1,"unlock")
run();check(maps==2 and uis==2,"unlock refresh")
state=nil;listener(nil,"hint");listener(nil,"world-leaving")
run();check(maps==2 and #tasks==0,"suspend loading")
state=stage(2);listener(state,"world-ready")
run();check(maps==3 and uis==3,"world ready resumes")
state=nil;listener(nil,"hint")
listener(nil,"stopped");run()
check(#tasks==0 and maps==3,"stop cancels effective work")
listener(nil,"session");run();check(maps==4,"fresh session resumes")
local refused=new({GetState=service.GetState,RegisterListener=function() return false end},offers,journey,function() error("unexpected schedule") end,function() return true end)
check(not refused.Install(candidate) and predicate==nil,"registration failure rolls back predicate")
print("STAGE4_REFRESH_BRIDGE_PASS checks="..checks)
