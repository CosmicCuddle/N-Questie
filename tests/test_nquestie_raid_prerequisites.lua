-- Synthetic contracts; actual compiler verification is in M0.
local names = {
    [9234] = "Icebane Gauntlets",
    [9235] = "Icebane Bracers",
    [9236] = "Icebane Breastplate",
    [9237] = "Glacial Cloak",
    [9238] = "Glacial Wrists",
    [9239] = "Glacial Gloves",
    [9240] = "Glacial Vest",
    [9241] = "Polar Bracers",
    [9242] = "Polar Gloves",
    [9243] = "Polar Tunic",
    [9244] = "Icy Scale Bracers",
    [9245] = "Icy Scale Gauntlets",
    [9246] = "Icy Scale Breastplate",
}
local db={questKeys={name=1,requiredLevel=4,questLevel=5,preQuestGroup=12,preQuestSingle=13},questData={}}
QuestieLoader={ImportModule=function(_,name) assert(name=="QuestieDB"); return db end}
local callback, checks
checks=0
local function check(v,label) assert(v,label); checks=checks+1 end
local function register(kind,fn) assert(kind=="questData" and not callback); callback=fn end
QuestieCompat={Is335=false,RegisterCorrection=register,NQuestieReviewedLevelRevision=4}
dofile("Compat/NQuestieReviewedRaidPrerequisites.lua")
check(callback==nil and QuestieCompat.NQuestieReviewedLevelRevision==4,"non-335 unchanged")
QuestieCompat.Is335=true
dofile("Compat/NQuestieReviewedRaidPrerequisites.lua")
check(type(callback)=="function" and QuestieCompat.NQuestieReviewedLevelRevision==5,"registration and migration")
local rows=db.questData
rows[9233]={[1]="Omarion's Handbook"}
for id,name in pairs(names) do rows[id]={[1]=name,[4]=60,[5]=60,[7]=3,[10]={{123}},[19]={529,42000}} end
rows[9247]={[1]="Unrelated",[4]=60,[5]=60}
local changes=callback()
local n=0
for id,fields in pairs(changes) do
    check(names[id]~=nil,"exact approved ID")
    n=n+1
    check(type(fields[13])=="table" and #fields[13]==1 and fields[13][1]==9233,"exact prerequisite")
    for k in pairs(fields) do check(k==13,"field confinement") end
    check(rows[id][13]==nil and rows[id][7]==3 and rows[id][10][1][1]==123 and rows[id][19][2]==42000,"source unchanged")
end
check(n==13 and changes[9247]==nil,"exact count")
for id,name in pairs(names) do
    local row=rows[id]
    row[1]="Wrong"; check(callback()[id]==nil,"name guard"); row[1]=name
    row[4]=59; check(callback()[id]==nil,"min guard"); row[4]=60
    row[5]=59; check(callback()[id]==nil,"level guard"); row[5]=60
    row[13]={1}; check(callback()[id]==nil,"single guard"); row[13]=nil
    row[12]={1}; check(callback()[id]==nil,"group guard"); row[12]=nil
    row[13]=false; check(callback()[id]==nil,"malformed guard"); row[13]=nil
    row[13]={9233}; check(callback()[id]==nil,"already applied"); row[13]=nil
    row[13]={}; row[12]={}; check(callback()[id]~=nil,"empty lists"); row[13]=nil; row[12]=nil
    rows[id]=nil; check(callback()[id]==nil,"missing row"); rows[id]=row
end
rows[9233][1]="Wrong"; check(next(callback())==nil,"parent identity")
rows[9233]=nil; check(next(callback())==nil,"missing parent")
db.questData=nil; check(next(callback())==nil,"missing database")
print("RAID_PREREQ01_PASS checks="..checks)
