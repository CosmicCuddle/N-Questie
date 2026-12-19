-- Independent expected relationship fixtures, synthetic DB only.
local expected = {
    questData = {
        [4182] = {name="Dragonkin Menace", fields={[2]={old=nil,new={{9562}}},[3]={old=nil,new={{9562}}}}},
        [4183] = {name="The True Masters", fields={[2]={old=nil,new={{9562}}},[3]={old=nil,new={{344}}},[13]={old=nil,new={4182}}}},
        [4184] = {name="The True Masters", fields={[2]={old=nil,new={{344}}},[3]={old=nil,new={{1748,29611}}},[13]={old=nil,new={4183}}}},
        [4185] = {name="The True Masters", fields={[2]={old=nil,new={{1748,29611}}},[3]={old=nil,new={{1748}}},[13]={old=nil,new={4184}}}},
        [4186] = {name="The True Masters", fields={[2]={old=nil,new={{1748}}},[3]={old=nil,new={{344}}},[13]={old=nil,new={4185}}}},
        [4264] = {name="A Crumpled Up Note", fields={[2]={old=nil,new={nil,nil,{11446}}},[13]={old=nil,new={4242}}}},
        [6402] = {name="Stormwind Rendezvous", fields={[3]={old={{12580}},new={{12580,17804}}}}},
    },
    npcData = {
        [344] = {name="Magistrate Solomon", fields={[10]={old={120,143,145,4223},new={120,143,145,4223,4184}},[11]={old={121,144,146,169,180},new={121,144,146,169,180,4183,4186}}}},
        [1748] = {name="Highlord Bolvar Fordragon", fields={[10]={old={6182,6501,7496},new={6182,6501,7496,4185,4186}},[11]={old={6403},new={6403,4184,4185}}}},
        [9562] = {name="Helendis Riverhorn", fields={[10]={old={4701},new={4701,4182,4183}},[11]={old={4701},new={4701,4182}}}},
        [17804] = {name="Squire Rowe", fields={[11]={old=nil,new={6402}}}},
        [29611] = {name="King Varian Wrynn", fields={[10]={old={396,6182,6187,7496,7782,13369,13371},new={396,6182,6187,7496,7782,13369,13371,4185}},[11]={old={396,6186,6187,7495,7781,12774,13188,13347,13370,13377,24597},new={396,6186,6187,7495,7781,12774,13188,13347,13370,13377,24597,4184}}}},
    },
    itemData = {
        [11446] = {name="A Crumpled Up Note", fields={[5]={old=nil,new=4264}}},
    },
}
local db={questKeys={name=1,startedBy=2,finishedBy=3,preQuestGroup=12,preQuestSingle=13},
    npcKeys={name=1,questStarts=10,questEnds=11},itemKeys={name=1,startQuest=5}}
QuestieLoader={ImportModule=function(_,name) assert(name=="QuestieDB"); return db end}
local callbacks,checks={},0
local function check(v,label) assert(v,label); checks=checks+1 end
local function copy(v) if type(v)~="table" then return v end local o={} for k,x in pairs(v) do o[k]=copy(x) end return o end
local function same(a,b)
    if a==b then return true end
    if type(a)~="table" or type(b)~="table" then return false end
    for k,v in pairs(a) do if not same(v,b[k]) then return false end end
    for k in pairs(b) do if a[k]==nil then return false end end
    return true
end
QuestieCompat={Is335=false,NQuestieReviewedLevelRevision=5,RegisterCorrection=function(d,f) assert(not callbacks[d]);callbacks[d]=f end}
dofile("Compat/NQuestieReviewedOnyxiaRelationships.lua")
check(next(callbacks)==nil and QuestieCompat.NQuestieReviewedLevelRevision==5,"non-335")
QuestieCompat.Is335=true
dofile("Compat/NQuestieReviewedOnyxiaRelationships.lua")
check(QuestieCompat.NQuestieReviewedLevelRevision==6,"revision")
local total=0
for d,rows in pairs(expected) do
    db[d]={}
    for id,spec in pairs(rows) do
        local row={[1]=spec.name,[99]={77}}
        for k,f in pairs(spec.fields) do row[k]=copy(f.old) end
        db[d][id]=row
    end
    db[d][999999]={[1]="Unrelated"}
    local original=copy(db[d])
    local changes=callbacks[d]()
    for id,fields in pairs(changes) do
        local spec=assert(rows[id])
        for k,v in pairs(fields) do
            total=total+1
            check(spec.fields[k] and same(v,spec.fields[k].new),"exact allowed value")
        end
        for k in pairs(spec.fields) do check(fields[k]~=nil,"expected field") end
    end
    check(same(db[d],original),"no source mutation")
    check(changes[999999]==nil,"unrelated row")
    for id,spec in pairs(rows) do
        local row=db[d][id]
        row[1]="Wrong";check(callbacks[d]()[id]==nil,"identity guard");row[1]=spec.name
        for k,f in pairs(spec.fields) do
            row[k]={999999};check(callbacks[d]()[id]==nil,"old field guard");row[k]=copy(f.old)
        end
        if d=="questData" and spec.fields[13] then
            row[12]={123};check(callbacks[d]()[id]==nil,"existing group guard");row[12]=nil
        end
        db[d][id]=nil;check(callbacks[d]()[id]==nil,"missing row");db[d][id]=row
        for k,f in pairs(spec.fields) do row[k]=copy(f.new) end
        check(callbacks[d]()[id]==nil,"already applied")
        db[d][id]=copy(original[id])
    end
    db[d]=nil;check(next(callbacks[d]())==nil,"missing database")
end
check(total==27,"approved field count")
print("ONYXIA_RELATIONSHIP01_PASS checks="..checks)
