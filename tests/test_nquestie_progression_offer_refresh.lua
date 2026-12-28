-- Exercise actual renderer, map queue and tooltip modules with synthetic UI.
assert(loadfile("Modules/Libs/QuestieLoader.lua"))()
QuestieCompat={Is335=true,C_Timer={},C_Map={},HBD={},HBDPins={}}
Questie={started=true,db={profile={},char={complete={},hidden={}}},Debug=function() end,
    ICON_TYPE_AVAILABLE=1,ICON_TYPE_AVAILABLE_GRAY=2,ICON_TYPE_REPEATABLE=3,
    ICON_TYPE_PVPQUEST=4,ICON_TYPE_EVENTQUEST=5,LOWLEVEL_RANGE=100,LOWLEVEL_OFFSET=101}
local m=function(n) return QuestieLoader:CreateModule(n) end
local jobs,passes={},{}
local thread=m("ThreadLib")
thread.ThreadSimple=function(fn) jobs[#jobs+1]=fn end
thread.Thread=function(fn) passes[#passes+1]=fn;return {Cancel=function() end} end
local db=m("QuestieDB")
local quests={}
for i=1,5 do quests[i]={Id=i,Starts={NPC={7}},requiredLevel=1,level=1} end
db.questData=quests;db.autoBlacklist={}
db.GetQuest=function(id) return quests[id] end
db.GetNPC=function() return {id=7,name="Synthetic",spawns={[1]={{10,10}}}} end
db.GetQuestTagInfo=function() end
db.IsActiveEventQuest=function() return false end
db.IsPvPQuest=db.IsActiveEventQuest;db.IsTrivial=db.IsActiveEventQuest
db.IsRepeatable=db.IsActiveEventQuest;db.IsDungeonQuest=db.IsActiveEventQuest;db.IsRaidQuest=db.IsActiveEventQuest
db.IsLevelRequirementsFulfilled=function() return true end
db.IsDoable=function(id) return id~=5 end
db.IsComplete=function() return 0 end
db.QueryQuestSingle=function(id,key) if id==1 and key=="childQuests" then return {2} end end
m("ZoneDB").GetDungeons=function() return {} end
m("QuestiePlayer").GetPlayerLevel=function() return 60 end
local player=m("QuestiePlayer");player.currentQuestlog={}
m("QuestieCorrections").hiddenQuests={}
m("QuestieQuestBlacklist").AQWarEffortQuests={}
m("IsleOfQuelDanas").quests={}
GetQuestGreenRange=function() return 5 end
IsInInstance=function() return false end
assert(loadfile("Modules/Map/QuestieMap.lua"))()
assert(loadfile("Modules/Tooltips/Tooltip.lua"))()
assert(loadfile("Modules/Quest/AvailableQuests.lua"))()
local map,tips,available=m("QuestieMap"),m("QuestieTooltips"),m("AvailableQuests")
local draws={}
map.DrawWorldIcon=function(_,data)
    draws[#draws+1]=data.Id
    return {}
end
local checks=0
local function check(v,label) assert(v,label);checks=checks+1 end
local locked={[2]=true,[3]=true}
available.DrawAvailableQuest(quests[3])
check(#draws==1,"no filter by default")
check(available.SetProgressionOfferPredicate(function(id) return locked[id] and "locked" or "unknown" end),"install test policy")
available.DrawAvailableQuest(quests[3])
check(#draws==1,"direct locked offer")
player.currentQuestlog[3]=true
available.DrawAvailableQuest(quests[3])
check(#draws==2,"accepted offer protected")
player.currentQuestlog[3]=nil
Questie.db.char.complete[3]=true
check(not available.IsProgressionOfferLocked(3),"completed history protected")
Questie.db.char.complete[3]=nil
player.currentQuestlog[1]=true
available.CalculateAndDrawAll()
passes[#passes]()
check(not db.activeChildQuests[2],"locked child not marked active")
check(#jobs==1,"ordinary unlocked quest queued; locked and normal blocked excluded")
locked[4]=true
jobs[1]()
check(#draws==2,"queued render rechecks fresh policy")
local function frame(id,name,kind,loaded)
    local f={data={Id=id,Type=kind},_loaded=loaded}
    function f:Unload()
        assert(self._loaded,"target queue detached before unload")
        self.unloaded=true;self.data=nil
        map.questIdFrames[id][name]=nil
    end
    _G[name]=f
    map.questIdFrames[id]=map.questIdFrames[id] or {}
    map.questIdFrames[id][name]=name
    return f
end
local a=frame(3,"NQtestA","available",false)
local b=frame(3,"NQtestB","available",false)
local c=frame(3,"NQtestC","complete",true)
local d=frame(4,"NQtestD","objective",true)
map:QueueDraw(map.ICON_MAP_TYPE,Questie,a)
map:QueueDraw(map.ICON_MINIMAP_TYPE,Questie,b)
map:QueueDraw(map.ICON_MAP_TYPE,Questie,d)
tips:RegisterQuestStartTooltip(3,"Starter",7,"m_7",true)
tips:RegisterQuestStartTooltip(3,"Finisher",8,"m_8")
tips:RegisterObjectiveTooltip(3,"m_7",{Index=1})
tips:RegisterQuestStartTooltip(99,"Other",7,"m_7",true)
m("QuestieQuest")._isResetting=true
check(not available.RefreshProgressionOffers() and not a.unloaded,"defer during reset")
m("QuestieQuest")._isResetting=nil
check(available.RefreshProgressionOffers(),"targeted refresh")
check(a.unloaded and b.unloaded and not c.unloaded and not d.unloaded,"available only")
check(#map._mapDrawQueue==1 and map._mapDrawQueue[1][2]==d and #map._minimapDrawQueue==0,"pending offer queues pruned")
check(tips.lookupByKey.m_7["3 Starter 7"]==nil,"offer tooltip removed")
check(tips.lookupByKey.m_7["3 1"] and tips.lookupByKey.m_7["99 Other 7"],"objective and other quest tooltip kept")
check(tips.lookupByKey.m_8["3 Finisher 8"] and #tips.lookupKeysByQuestId[3]==2,"finisher and reverse index kept")
check(available.SetProgressionOfferPredicate(nil) and not available.IsProgressionOfferLocked(3),"reversible policy")
QuestieCompat.Is335=false
check(not available.SetProgressionOfferPredicate(function() return "locked" end),"other client cannot enable")
print("STAGE4_OFFER_REFRESH_PASS checks="..checks)
-- Exercise actual pilot activation with synthetic UI.
checks=0
local state,listener=nil,nil
local timers={}
local service=m("NQuestieProgression")
service.GetState=function() return state end
service.RegisterListener=function(fn) listener=fn;return true end
m("QuestieJourney").RefreshProgressionSuggestions=function() return true end
QuestieCompat.C_Timer.After=function(delay,fn) timers[#timers+1]={delay,fn} end
InCombatLockdown=function() return false end
local function loadModule(name) assert(loadfile("Modules/Libs/"..name..".lua"))() end
local toc=assert(io.open("Questie-335.toc")):read("*a")
local order=toc:find("Questie.lua\n",1,true)
for _,name in ipairs({"NQuestieProgressionEligibility","NQuestieProgressionRewardPilot","NQuestieProgressionRewardBatch02","NQuestieProgressionCompoundAV","NQuestieProgressionRestoredBloodKnight","NQuestieProgressionPilotActivation"}) do
    local pos=toc:find("Modules\\Libs\\"..name..".lua",1,true)
    check(pos and order and pos>order,"activation TOC ordering");order=pos
end
loadModule("NQuestieProgressionEligibility");loadModule("NQuestieProgressionRewardPilot");loadModule("NQuestieProgressionRewardBatch02");loadModule("NQuestieProgressionCompoundAV");loadModule("NQuestieProgressionRestoredBloodKnight");loadModule("NQuestieProgressionRefresh")
loadModule("NQuestieProgressionPilotActivation")
check(not listener and #timers==0,"non-335 inert")
QuestieCompat.Is335=true
local catalogue=m("NQuestieProgressionRewardPilot")
local correct=catalogue.Rows[1].rewardQuest
catalogue.Rows[1].rewardQuest=66001
loadModule("NQuestieProgressionPilotActivation")
check(not listener,"unexpected rule refused")
catalogue.Rows[1].rewardQuest=correct
loadModule("NQuestieProgressionPilotActivation")
check(listener and #timers==1,"real activation installs one refresh owner")
loadModule("NQuestieProgressionPilotActivation")
check(#timers==1,"duplicate activation inert")
check(not available.IsProgressionOfferLocked(8320),"unknown fallback")
state={raw=6,effective=6,limit=0,enabled=true,age=0,character="Test",realm="Realm",rewardMask=0}
listener(state,"verified")
for _,row in ipairs(catalogue.Rows) do check(available.IsProgressionOfferLocked(row.quest),"exact missing flag") end
check(not available.IsProgressionOfferLocked(1207),"unrelated quest unchanged")
state.rewardMask=36
listener(state,"verified")
for _,row in ipairs(catalogue.Rows) do check(available.IsProgressionOfferLocked(row.quest)==(row.rewardQuest==66005),"independent reward groups") end
state.rewardMask=0
player.currentQuestlog[9221]=true
check(not available.IsProgressionOfferLocked(9221),"accepted repeatable protected")
player.currentQuestlog[9221]=nil
Questie.db.char.complete[9221]=true
db.IsRepeatable=function(id) return id>=9221 and id<=9228 end
check(available.IsProgressionOfferLocked(9221),"completed repeatable reoffer gated")
check(not available.IsProgressionOfferLocked(9221,true),"completed repeatable history retained")
Questie.db.char.complete[8320]=true
check(not available.IsProgressionOfferLocked(8320),"completed nonrepeatable protected")
state.enabled=false
check(not available.IsProgressionOfferLocked(9415),"disabled IP fallback")
state.enabled=true;state.age=360
check(not available.IsProgressionOfferLocked(9415),"expired fallback")
state=nil
check(not available.IsProgressionOfferLocked(9415),"unknown fallback")
print("STAGE4_PILOT_ACTIVATION_PASS checks="..checks)
checks=0
local batch=m("NQuestieProgressionRewardBatch02").Rows
local function snapshot(mask)
    state={raw=18,effective=1,limit=1,enabled=true,age=0,character="Test",realm="Realm",rewardMask=mask}
    listener(state,"verified")
end
for _,row in ipairs(batch) do
    snapshot(0)
    check(available.IsProgressionOfferLocked(row.quest)==(row.kind=="rewarded"),"active zero mask")
    snapshot(2^(row.rewardQuest-66001))
    check(available.IsProgressionOfferLocked(row.quest)==(row.kind=="not-rewarded"),"active exact reward")
    snapshot(262143-2^(row.rewardQuest-66001))
    check(available.IsProgressionOfferLocked(row.quest)==(row.kind=="rewarded"),"unrelated bits")
    snapshot(row.kind=="rewarded" and 0 or 262143)
    player.currentQuestlog[row.quest]=true
    check(not available.IsProgressionOfferLocked(row.quest),"accepted protected")
    player.currentQuestlog[row.quest]=nil
    Questie.db.char.complete[row.quest]=true
    check(not available.IsProgressionOfferLocked(row.quest,true),"history protected")
    Questie.db.char.complete[row.quest]=nil
end
for _,id in ipairs({8271,8272,10445,9260,9261,9262,9263,9264,9265,7401,7402,
    7421,7422,7423,7424,7425,7426,7427,7428,7381,7382,1207,2001}) do
    snapshot(262143);check(not available.IsProgressionOfferLocked(id),"held or unrelated")
    snapshot(0);check(not available.IsProgressionOfferLocked(id),"held or unrelated")
end
snapshot(0);state.enabled=false
check(not available.IsProgressionOfferLocked(11451),"disabled fallback")
snapshot(262143);state.age=360
check(not available.IsProgressionOfferLocked(7161),"expired fallback")
state=nil
check(not available.IsProgressionOfferLocked(11451),"unknown fallback")
-- Reuse actual activation module with a capture stub to test safe fallback,
-- not another real refresh owner in the running fixture.
local activation=m("NQuestieProgressionPilotActivation")
local refresh=m("NQuestieProgressionRefresh")
local installed
refresh.Install=function(evaluator) installed=evaluator;return true end
local function retry()
    activation.private.installed=nil
    installed=nil
    loadModule("NQuestieProgressionPilotActivation")
    check(installed~=nil,"original pilot survives malformed second batch")
    check(installed.Evaluate(8320,{raw=0,effective=0,limit=0,age=0,enabled=true,rewardMask=0})=="locked","pilot survives")
    check(installed.Evaluate(11451,{raw=0,effective=0,limit=0,age=0,enabled=true,rewardMask=0})=="unknown","no partial batch")
end
local saved=batch[1].kind
batch[1].kind="not-rewarded";retry();batch[1].kind=saved
local source=batch[1].source
batch[1].source="";retry();batch[1].source=source
m("NQuestieProgressionRewardBatch02").Rows=nil;retry()
m("NQuestieProgressionRewardBatch02").Rows=batch
print("STAGE4_BATCH02_ACTIVATION_PASS checks="..checks)
checks=0
local compound=m("NQuestieProgressionCompoundAV").Rows
local function installCompound()
    activation.private.installed=nil
    installed=nil
    loadModule("NQuestieProgressionPilotActivation")
    check(installed~=nil,"combined evaluator installed")
end
installCompound()
local function eval(id,mask,av,accepted,completed)
    return installed.Evaluate(id,{raw=18,effective=1,limit=1,age=0,enabled=true,
        rewardMask=mask,compoundMask=av},accepted,completed)
end
for _,mask in ipairs({0,16}) do
    for av=0,3 do
        check(eval(8271,mask,av)==(mask==16 and av%2==0 and "not-blocked" or "locked"),"Stormpike exact")
        check(eval(8272,mask,av)==(mask==16 and math.floor(av/2)==0 and "not-blocked" or "locked"),"Frostwolf exact")
    end
end
check(eval(8271,16,nil)=="unknown","missing ordinary evidence")
check(eval(8271,0,0,true,false)=="protected","accepted")
check(eval(8272,0,0,false,true)=="protected","history")
check(eval(8320,0,0)=="locked" and eval(8320,4,0)=="not-blocked","original pilot")
check(eval(7161,0,0)=="not-blocked" and eval(7161,128,0)=="locked","original batch02")
check(eval(109681,0,0)=="not-blocked","restored exact absent flag")
check(eval(10445,0,0)=="unknown","blacklist held")
local excluded=compound[1].excludeQuest
compound[1].excludeQuest=7181;installCompound()
check(eval(8271,0,0)=="unknown" and eval(8272,0,0)=="unknown","invalid compound atomically omitted")
check(eval(8320,0,0)=="locked" and eval(11451,0,0)=="locked","28 survive invalid compound")
compound[1].excludeQuest=excluded
local source=compound[1].source
compound[1].source="";installCompound()
check(eval(8271,0,0)=="unknown" and eval(11451,0,0)=="locked","invalid metadata safe fallback")
compound[1].source=source
m("NQuestieProgressionCompoundAV").Rows=nil;installCompound()
check(eval(8271,0,0)=="unknown" and eval(7161,128,0)=="locked","missing compound safe fallback")
m("NQuestieProgressionCompoundAV").Rows=compound
print("STAGE4_COMPOUND_ACTIVATION_PASS checks="..checks)

-- The two restored rules use a narrower unknown-evidence policy.
checks=0
installCompound()
local restored=m("NQuestieProgressionRestoredBloodKnight").Rows
for _,id in ipairs({109681,109684}) do
    check(eval(id,0,0)=="not-blocked","restored absent bit")
    check(eval(id,2048,0)=="locked","restored received bit")
    check(eval(id,262143-2048,3)=="not-blocked","other reward bits irrelevant")
    check(installed.Evaluate(id,nil)=="locked","unknown new offer suppressed")
    check(installed.Evaluate(id,{raw=0,effective=0,limit=0,age=360,enabled=true,rewardMask=0})=="locked","stale new offer suppressed")
    check(installed.Evaluate(id,{raw=0,effective=0,limit=0,age=0,enabled=false,rewardMask=0})=="locked","disabled new offer suppressed")
    check(installed.Evaluate(id,nil,true,false)=="protected","accepted retained")
    check(installed.Evaluate(id,nil,false,true)=="protected","history retained")
    check(eval(id,nil,0)=="locked","missing mask suppressed")
    state=nil
    check(available.IsProgressionOfferLocked(id),"actual offer guard")
    player.currentQuestlog[id]=true
    check(not available.IsProgressionOfferLocked(id),"actual accepted guard")
    player.currentQuestlog[id]=nil
    Questie.db.char.complete[id]=true
    check(not available.IsProgressionOfferLocked(id,true),"actual history guard")
    Questie.db.char.complete[id]=nil
end
check(installed.Evaluate(8320,nil)=="unknown" and installed.Evaluate(9681,nil)=="unknown","old unknown policy unchanged")
check(eval(9681,2048,0)=="not-blocked" and eval(9684,0,0)=="locked","later variant unchanged")
local reward=restored[1].rewardQuest
restored[1].rewardQuest=66008;installCompound()
check(eval(109681,0,0)=="locked" and eval(109684,0,0)=="locked","malformed restored pair fails closed")
check(eval(8320,0,0)=="locked" and eval(8271,16,0)=="not-blocked","existing restrictions survive malformed restored pair")
restored[1].rewardQuest=reward
m("NQuestieProgressionRestoredBloodKnight").Rows=nil;installCompound()
check(eval(109681,0,0)=="locked" and eval(109684,0,0)=="locked","missing restored pair fails closed")
m("NQuestieProgressionRestoredBloodKnight").Rows=restored
print("STAGE4_RESTORED_ACTIVATION_PASS checks="..checks)

-- The Plainsrunning policy is independently installed and restricted to
-- its exact ten IDs. It cannot remove or unlock an existing IP gate.
checks=0
QuestieCompat.Is335=true
-- Earlier pilot fixture marked 8320 complete; start this scenario as a new offer.
Questie.db.char.complete[8320]=nil
check(available.SetProgressionOfferPredicate(function(id)
    return (id==8320 or id==91000) and "locked" or "unknown"
end),"IP slot installed")
local plrCalls=0
check(available.SetPlainsrunningOfferPredicate(function(id)
    plrCalls=plrCalls+1
    return id==91000 and "not-blocked" or "unknown"
end),"Plainsrunning slot installed")
check(available.IsProgressionOfferLocked(8320),"IP lock retained")
check(available.IsProgressionOfferLocked(91000),"IP lock wins over local pass")
check(available.IsProgressionOfferLocked(91004),"unknown dialogue locks offer")
check(not available.IsProgressionOfferLocked(1207),"unrelated custom quest unaffected")
check(plrCalls==1,"scope and IP short circuit")
player.currentQuestlog[91004]=true
check(not available.IsProgressionOfferLocked(91004),"accepted trial protected")
player.currentQuestlog[91004]=nil
Questie.db.char.complete[91004]=true
check(not available.IsProgressionOfferLocked(91004,true),"historical trial protected")
Questie.db.char.complete[91004]=nil
check(available.SetProgressionOfferPredicate(nil),"independent IP clearing")
check(available.IsProgressionOfferLocked(91004),"local slot survives IP clearing")
check(not available.IsProgressionOfferLocked(91000),"local verified pass")
check(available.SetPlainsrunningOfferPredicate(nil),"local slot reversible")
check(not available.IsProgressionOfferLocked(91004),"no local predicate no change")
QuestieCompat.Is335=false
check(not available.SetPlainsrunningOfferPredicate(function() return "locked" end),"other client refused")
print("NQ_PLAINSRUNNING_OFFER_COMPOSITION_PASS checks="..checks)
