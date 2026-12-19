local db={npcKeys={name=1,spawns=7,zoneID=9},npcData={}}
local callback,checks=nil,0
local function check(v,msg) assert(v,msg);checks=checks+1 end
QuestieLoader={ImportModule=function(_,name) assert(name=="QuestieDB");return db end}
QuestieCompat={Is335=false,NQuestieReviewedLevelRevision=6,RegisterCorrection=function(d,f) assert(d=="npcData" and not callback);callback=f end}
dofile("Compat/NQuestieReviewedBolvarMarker.lua")
check(not callback and QuestieCompat.NQuestieReviewedLevelRevision==6,"non-335 unchanged")
QuestieCompat.Is335=true
dofile("Compat/NQuestieReviewedBolvarMarker.lua")
check(type(callback)=="function" and QuestieCompat.NQuestieReviewedLevelRevision==7,"registered revision")
local row={[1]="Highlord Bolvar Fordragon",[9]=0,[10]={6182,6501,7496,4185,4186},[11]={6403,4184,4185}}
db.npcData[1748]=row
db.npcData[29611]={[1]="King Varian Wrynn",[7]={[1519]={{79.99,38.47}}},[9]=1519}
local c=callback()
check(c[1748] and c[29611]==nil,"only Bolvar")
local n=0;for k in pairs(c[1748]) do check(k==7 or k==9,"field confinement");n=n+1 end
check(n==2 and c[1748][9]==1519,"exact two fields")
local point=c[1748][7][1519][1]
check(point[1]==80.18 and point[2]==38.78 and #c[1748][7][1519]==1,"exact point")
check(row[7]==nil and row[9]==0 and row[10][5]==4186 and row[11][3]==4185,"source not modified")
point[1]=0;check(callback()[1748][7][1519][1][1]==80.18,"independent return")
row[1]="Wrong";check(next(callback())==nil,"identity");row[1]="Highlord Bolvar Fordragon"
row[9]=1519;check(next(callback())==nil,"zone guard");row[9]=0
row[7]={[1519]={{1,2}}};check(next(callback())==nil,"existing point guard")
row[7]=false;check(next(callback())==nil,"malformed guard")
row[7]={};check(callback()[1748]~=nil,"empty spawn guard")
row[7]=nil;db.npcData[1748]=nil;check(next(callback())==nil,"missing NPC")
db.npcData=nil;check(next(callback())==nil,"missing database")
print("BOLVAR_MARKER01_PASS checks="..checks)
