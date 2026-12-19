-- Actual search and zone collector, no database changes or native UI claims.
assert(loadfile("Modules/Libs/QuestieLoader.lua"))()
local m=function(n) return QuestieLoader:CreateModule(n) end
local db=m("QuestieDB")
local names={[1]="Alpha",[2]="Alpha Future",[3]="Alpha Repeat",[4]="Alpha History",
    [5]="Alpha Active",[6]="Alpha Missing",[7]="Alpha Unobtainable",[8]="Alpha Exclusive",
    [9]="Alpha Hidden",[10]="Alpha Group",[11]="Alpha Group Unobtainable",[12]="Alpha Child"}
db.QuestPointers=names;db.NPCPointers={[2]=true};db.ObjectPointers={[2]=true};db.ItemPointers={[2]=true}
db.QueryQuestSingle=function(id) return names[id] end
db.QueryNPCSingle=function() return "Alpha NPC" end
db.QueryObjectSingle=function() return "Alpha Object" end
db.QueryItemSingle=function() return "Alpha Item" end
local locked={[2]=true,[3]=true,[4]=true,[6]=true,[7]=true,[8]=true,[9]=true,[10]=true,[11]=true,[12]=true}
local active={[5]=true}
Questie={db={profile={},char={complete={[4]=true}}}}
local predicate=m("AvailableQuests")
local enabled=false
predicate.IsProgressionOfferLocked=function(id)
    return enabled and locked[id] and not active[id] and not Questie.db.char.complete[id]
end
db.QueryQuest=function(id)
    local q={}
    if id==6 then q[4]=99 end
    if id==7 then q[6]=7 end
    if id==8 then q[1]={4} end
    if id==10 then q[5]={99} end
    if id==11 then q[5]={7} end
    if id==12 then q[3]=4 end
    return q
end
db.IsExclusiveQuestInQuestLogOrComplete=function() return true end
db.IsPreQuestSingleFulfilled=function(_,v) return not v end
db.IsPreQuestGroupFulfilled=db.IsPreQuestSingleFulfilled
db.IsRepeatable=function(id) return id==3 end
m("QuestieReputation").HasReputation=function(_,min) return not min end
m("QuestieCorrections").hiddenQuests={[9]=true}
m("QuestieEvent").IsEventQuest=function() return false end
m("QuestieLib").GetColoredQuestName=function(_,id) return names[id] end
m("QuestieLib").SortQuestIDsByLevel=function(_,ids)
    local a={};for i,id in ipairs(ids) do a[i]={1,id} end;return a
end
local journey=m("QuestieJourney");journey.zoneMap={[1]={1,2,3,4,5,6,7,8,9,10,11,12}}
QuestieLoader._modules.l10n=function(s) return s end
LibStub=function() return {} end
tinsert=table.insert
assert(loadfile("Modules/Journey/QuestieSearch.lua"))()
assert(loadfile("Modules/Journey/tabs/QuestsByZone/QuestsByZone.lua"))()
local search=m("QuestieSearch")
local checks=0
local function check(v,msg) assert(v,msg);checks=checks+1 end
local function count(t) local n=0;for _ in pairs(t) do n=n+1 end;return n end
local function has(tree,i,id)
    for _,row in pairs(tree[i].children) do if row.value==id then return true end end
    return false
end
search:ByName("Alpha")
check(count(search:GetDisplayResults("quest"))==12,"dormant raw results")
enabled=true
local d=search:GetDisplayResults("quest")
check(d[1] and d[4] and d[5] and not d[2] and not d[3],"broad suggestions filtered, history active kept")
check(count(search.LastResult.quest)==12,"raw cache unchanged")
check(search:GetDisplayResults("npc")[2] and search:GetDisplayResults("item")[2] and search:GetDisplayResults("object")[2],"nonquest unchanged")
locked[2]=nil
check(search:GetDisplayResults("quest")[2],"unlock reappears without new search")
locked[2]=true
search:ByName("Alpha Future")
check(search:GetDisplayResults("quest")[2],"exact name direct lookup")
search:ByName('"Alpha Future"')
check(search:GetDisplayResults("quest")[2],"quoted exact name")
search:ByID("2")
check(search:GetDisplayResults("quest")[2] and not search:GetDisplayResults("quest")[12],"exact id vs partial id")
search:ByID('"2"')
check(search:GetDisplayResults("quest")[2],"quoted id")
local zone=journey.private.questsByZone
enabled=false
local baseline=zone:CollectZoneQuests(1)
check(has(baseline,1,2) and has(baseline,4,3) and has(baseline,2,6) and has(baseline,2,10),"dormant zone unchanged")
enabled=true
local tree=zone:CollectZoneQuests(1)
check(has(tree,1,1) and has(tree,1,5) and not has(tree,1,2),"available suggestions")
check(not has(tree,4,3) and not has(tree,2,6) and not has(tree,2,10),"repeatable and prerequisite suggestions")
check(has(tree,3,4) and has(tree,3,8) and has(tree,3,12),"completed and existing historical equivalents")
check(has(tree,5,7) and has(tree,5,11) and not has(tree,5,2),"permanent categories unchanged")
check(not has(tree,1,9),"blacklist preserved")
check(tree.numquests==7,"counts match displayed categories")
locked[2]=nil
check(has(zone:CollectZoneQuests(1),1,2),"zone unlock")
enabled=false
check(zone:CollectZoneQuests(1).numquests==baseline.numquests,"reversible")
-- Verify actual UI boundaries consume display projection rather than raw cache.
local f=assert(io.open("Modules/Journey/QuestieSearchResults.lua","r"))
local ui=f:read("*a");f:close()
check(ui:find("pairs(QuestieSearch:GetDisplayResults(resultType))",1,true),"render projection")
check(ui:find("pairs(QuestieSearch:GetDisplayResults(type))",1,true),"count projection")
check(ui:find("not AvailableQuests.IsProgressionOfferLocked(v)",1,true),"starter suggestions guard")
print("STAGE4_SEARCH_ZONE_PASS checks="..checks)
