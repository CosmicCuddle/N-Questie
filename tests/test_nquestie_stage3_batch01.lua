-- Synthetic guarded level correction contracts (no SQL or player data).
local expected = {
    [567] = {17, 28, 19, 28, "Dangerous!"},
    [684] = {29, 39, 30, 39, "Wanted!  Marez Cowl"},
    [685] = {29, 40, 30, 40, "Wanted!  Otto and Falconcrest"},
    [1102] = {23, 27, 29, 34, "A Vengeful Fate"},
    [2781] = {38, 46, 39, 46, "WANTED: Caliph Scorpidsting"},
    [2875] = {38, 45, 40, 45, "WANTED: Andre Firebeard"},
    [3341] = {33, 37, 37, 42, "Bring the End"},
    [3636] = {32, 37, 39, 42, "Bring the Light"},
    [5147] = {20, 29, 25, 29, "Wanted - Arnak Grimtotem"},
    [5501] = {29, 32, 33, 39, "Bone Collector"},
    [7703] = {56, 60, 60, 60, "Unfinished Gordok Business"},
    [7861] = {44, 51, 46, 51, "Wanted: Vile Priestess Hexx and Her Minions"},
    [7862] = {44, 51, 46, 51, "Job Opening: Guard Captain of Revantusk Village"},
    -- Owner-approved batch 02 (19 Dec 2026).
    [604] = {37, 42, 37, 43, "The Bloodsail Buccaneers"},
    [608] = {37, 42, 37, 45, "The Bloodsail Buccaneers"},
    [4082] = {48, 54, 50, 54, "KILL ON SIGHT: High Ranking Dark Iron Officials"},
    [7877] = {56, 60, 57, 60, "The Treasure of the Shen'dralar"},
    -- Owner-approved batch 03 (19 Dec 2026).
    [594] = {42, 42, 45, 45, "Message in a Bottle"},
    [630] = {42, 42, 45, 51, "Message in a Bottle"},
    [1100] = {23, 27, 29, 34, "Lonebrow's Journal"},
    [1101] = {23, 27, 29, 34, "The Crone of the Kraul"},
    [3181] = {40, 43, 40, 48, "The Horn of the Beast"},
    [3182] = {40, 43, 40, 48, "Proof of Deed"},
    [3201] = {40, 43, 40, 48, "At Last!"},
    [8424] = {50, 52, 50, 53, "War on the Shadowsworn"},
    -- Owner-approved batch 04 (19 Dec 2026).
    [3367] = {40, 46, 40, 48, "Suntara Stones"},
    [3368] = {40, 46, 40, 48, "Suntara Stones"},
    [3371] = {40, 46, 40, 55, "Dwarven Justice"},
    [3372] = {40, 46, 40, 52, "Release Them"},
    [3566] = {40, 46, 40, 52, "Rise, Obsidion!"},
}
local db={questKeys={name=1,requiredLevel=4,questLevel=5},questData={}}
QuestieLoader={ImportModule=function(_,name) assert(name=="QuestieDB"); return db end}
local callback
local function register(kind,fn) assert(kind=="questData" and not callback); callback=fn end
local count=0
local function check(v,label) assert(v,label); count=count+1 end
QuestieCompat={Is335=false,RegisterCorrection=register}
dofile("Compat/NQuestieReviewedStage3Batch01Levels.lua")
check(callback==nil and QuestieCompat.NQuestieReviewedLevelRevision==nil,"non-335 no change")
QuestieCompat.Is335=true
dofile("Compat/NQuestieReviewedStage3Batch01Levels.lua")
check(type(callback)=="function" and QuestieCompat.NQuestieReviewedLevelRevision==4,"335 registration")
for id,v in pairs(expected) do db.questData[id]={[1]=v[5],[4]=v[1],[5]=v[2],[10]={{123}},[17]=42} end
db.questData[999999]={[1]="Unrelated",[4]=1,[5]=2}
local changes=callback()
local n=0
for id,fields in pairs(changes) do
    local v=assert(expected[id],"unexpected id")
    n=n+1
    check(fields[4]==(v[1]~=v[3] and v[3] or nil),"minimum "..id)
    check(fields[5]==(v[2]~=v[4] and v[4] or nil),"nominal "..id)
    for k in pairs(fields) do check(k==4 or k==5,"field confinement") end
    check(db.questData[id][4]==v[1] and db.questData[id][5]==v[2] and db.questData[id][10][1][1]==123 and db.questData[id][17]==42,"source unchanged")
end
check(n==30 and changes[999999]==nil,"exact approved ids")
for id,v in pairs(expected) do
    local row=db.questData[id]
    row[1]="Wrong identity"; check(callback()[id]==nil,"title guard"); row[1]=v[5]
    row[4]=v[1]+1; check(callback()[id]==nil,"minimum guard"); row[4]=v[1]
    row[5]=v[2]+1; check(callback()[id]==nil,"nominal guard"); row[5]=v[2]
    db.questData[id]=nil; check(callback()[id]==nil,"missing guard"); db.questData[id]=row
    row[4],row[5]=v[3],v[4]; check(callback()[id]==nil,"already corrected guard")
end
db.questData=nil
check(next(callback())==nil,"missing database guard")
print("STAGE3_BATCH01_04_PASS checks="..count)
