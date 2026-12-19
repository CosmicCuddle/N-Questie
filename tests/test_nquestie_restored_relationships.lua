local q={name=1,startedBy=2,finishedBy=3,specialFlags=24}
local n={questStarts=10}
local db={questKeys=q,npcKeys=n,questData={
 [7181]={[1]="The Legend of Korrak",[3]={{13840}},[24]=1,[10]={99}},
 [7202]={[1]="Korrak the Bloodrager",[3]={{13841}},[24]=1},
 [9681]={[1]="A Study in Power",[2]={{17717,17718}},[3]={{17718}}},
 [7381]={[1]="The Return of Korrak",[24]=1}
},npcData={[13840]={[10]={7381}},[13841]={[10]={7382}},[17718]={[10]={9684,9681,42}}}}
QuestieLoader={ImportModule=function() return db end}
local callbacks={}
QuestieCompat={Is335=false,RegisterCorrection=function(k,f) callbacks[k]=f end}
local checks=0
local function check(v) assert(v);checks=checks+1 end
dofile("Compat/NQuestieReviewedRestoredRelationships.lua");check(not next(callbacks))
QuestieCompat.Is335=true
dofile("Compat/NQuestieReviewedRestoredRelationships.lua")
check(QuestieCompat.NQuestieReviewedLevelRevision==8)
local a,b=callbacks.questData(),callbacks.npcData()
check(a[7181][2][1][1]==13840 and a[7181][24]==0)
check(a[7202][2][1][1]==13841 and a[7202][24]==0)
check(#a[9681][2][1]==1 and a[9681][2][1][1]==17717)
check(not a[7381] and not a[7181][10] and db.questData[7181][10][1]==99)
check(b[13840][10][1]==7381 and b[13840][10][2]==7181)
check(b[13841][10][1]==7382 and b[13841][10][2]==7202)
check(#b[17718][10]==2 and b[17718][10][1]==9684 and b[17718][10][2]==42)
check(db.npcData[17718][10][2]==9681)
for id,fields in pairs(a) do for k,v in pairs(fields) do db.questData[id][k]=v end end
for id,fields in pairs(b) do for k,v in pairs(fields) do db.npcData[id][k]=v end end
check(not next(callbacks.questData()) and not next(callbacks.npcData()))
db.questData[7181][2]={{123}}
check(not callbacks.questData()[7181] and not callbacks.npcData()[13840])
db.questData[9681][1]="Wrong"
db.npcData[17718][10]={9681,9684}
check(not callbacks.questData()[9681] and not callbacks.npcData()[17718])
print("RESTORED_RELATIONSHIPS_PASS checks="..checks)
