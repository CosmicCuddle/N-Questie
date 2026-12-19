local data=assert(loadfile("Compat/NQuestieRestoredBloodKnightCandidate.lua"))()
local new=assert(loadfile("Modules/Libs/NQuestieProgressionEligibility.lua"))()
local checks=0
local function check(v,label) assert(v,label);checks=checks+1 end
local registry,db
local function fixture()
    registry={}
    db={questKeys={name=1,startedBy=2,finishedBy=3,requiredLevel=4,questLevel=5,requiredRaces=6,
        requiredClasses=7,objectives=10,sourceItemId=11,preQuestGroup=12,preQuestSingle=13,
        exclusiveTo=16,zoneOrSort=17,nextQuestInChain=22,questFlags=23,specialFlags=24,parentQuest=25},
        npcKeys={questStarts=10,questEnds=11},objectKeys={questStarts=4,questEnds=5},
        questData={[9678]={},[9685]={},[9681]={},[9684]={}},
        npcData={[17717]={[10]={9678,9681,9685},[11]={9678,9684,9685}},[17718]={[10]={9684},[11]={9681}}},
        itemData={[24156]={},[24157]={}},objectData={}}
    QuestieCompat={Is335=true,RegisterCorrection=function(name,callback) registry[name]=callback end}
    QuestieLoader={ImportModule=function() return db end}
    NQuestieCustomQuestData={quests=data.quests}
end
local function loadRecords() dofile("tests/compat/nq_restored_loader_candidate.lua");return registry.questData() end
fixture()
local q=loadRecords()
check(q[109681] and q[109684],"both explicit records admitted")
check(q[109681][5]==-1 and q[109681][7]==2 and q[109681][6]==512,"scaled class/race")
check(q[109681][13][1]==9678 and not q[109681][10],"no invented objective")
check(q[109684][13][1]==109681 and q[109684][22]==9685,"alternate chain")
check(q[109684][11]==24157 and q[109684][10][3][1][1]==24156,"provided item distinct from objective")
check(q[109681][2][1][1]==17717 and q[109681][3][1][1]==17718,"first NPC directions")
check(q[109684][2][1][1]==17718 and q[109684][3][1][1]==17717,"second NPC directions")
check(not q[9681] and not q[9684] and not q[9685],"existing records untouched")
local npcs=registry.npcData()
local function has(list,id) for _,v in ipairs(list or {}) do if v==id then return true end end end
check(has(npcs[17717][10],109681) and has(npcs[17717][11],109684),"first reverse")
check(has(npcs[17718][10],109684) and has(npcs[17718][11],109681),"second reverse")
check(has(npcs[17717][10],9681) and has(npcs[17718][10],9684),"existing offers preserved")
check(not has(db.npcData[17717][10],109681),"raw source immutable")
local alt=data.SuccessorCorrection(q,{9684,63866})
check(alt and #alt==3 and alt[3]==109684,"append alternative")
check(not data.SuccessorCorrection(q,{9684,42}),"unexpected prerequisite protected")
fixture();db.itemData[24157]=nil;q=loadRecords()
check(not q[109684] and not data.SuccessorCorrection(q,{9684,63866}),"missing source item")
fixture();db.questData[109681]={};q=loadRecords()
check(not q[109681] and not data.SuccessorCorrection(q,{9684,63866}),"existing record protected")
fixture();db.questKeys.sourceItemId=99;q=loadRecords();check(not q[109684],"schema mismatch")
fixture();data.quests[109684].sourceItemId=-1;q=loadRecords();check(not q[109684],"invalid item")
data.quests[109684].sourceItemId=24157
local e=assert(new(data.rewardRules))
for _,id in ipairs({109681,109684}) do
    local state={raw=12,effective=12,limit=0,age=0,enabled=true,rewardMask=0}
    check(e.Evaluate(id,state)=="not-blocked","absent reward")
    state.rewardMask=2048;check(e.Evaluate(id,state)=="locked","rewarded")
    check(e.Evaluate(id,state,true,false)=="protected","accepted")
    check(e.Evaluate(id,state,false,true)=="protected","history")
    state.rewardMask=nil;check(e.Evaluate(id,state)=="unknown","unknown not zero")
end
local f=assert(io.open("Questie-335.toc","r"));local toc=f:read("*a");f:close()
check(not toc:find("NQuestieRestoredBloodKnightCandidate.lua",1,true),"inactive candidate")
print("RESTORED_BLOOD_KNIGHT_PASS checks="..checks)

local function activeRecords()
    dofile("Compat/NQuestieCustomQuestLoader.lua")
    return registry.questData()
end
local function activeFixture()
    fixture()
    db.questData[9685][13]={9684,63866}
end
activeFixture()
q=activeRecords()
check(q[109681] and q[109684] and q[9685][13][3]==109684,"active atomic pair and successor")
check(q[109684][11]==24157 and q[109684][10][3][1][1]==24156,"active item fields")
npcs=registry.npcData()
check(has(npcs[17717][10],109681) and has(npcs[17718][10],109684),"active reverse indexes")
check(not has(db.npcData[17717][10],109681),"active source unchanged before application")
activeFixture();db.itemData[24157]=nil;q=activeRecords()
check(not q[109681] and not q[109684] and not q[9685],"missing item suppresses whole pair")
check(not registry.npcData()[17717] and not registry.npcData()[17718],"no partial reverse links")
activeFixture();db.questData[9685][13]={9684,42};q=activeRecords()
check(not q[109681] and not q[109684] and not q[9685],"unexpected predecessor suppresses pair")
activeFixture();db.questData[109681]={};q=activeRecords()
check(not q[109681] and not q[109684] and not q[9685],"existing quest protected")
activeFixture();db.npcData[17718][10]={}
for i=1,255 do db.npcData[17718][10][i]=500000+i end
q=activeRecords()
check(not q[109681] and not q[109684] and not q[9685],"full reverse index suppresses pair")
activeFixture();db.questData[9678]=nil;q=activeRecords()
check(not q[109681] and not q[109684] and not q[9685],"missing prerequisite suppresses pair")
print("RESTORED_ACTIVE_LOADER_PASS")
