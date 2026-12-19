-- Owner-approved Onyxia relationship batch 01; only the 27 listed fields.
-- Exact source guards; preserve existing order and all unrelated fields.
if not (QuestieCompat and QuestieCompat.Is335 and QuestieCompat.RegisterCorrection) then return end
local QuestieDB = QuestieLoader:ImportModule("QuestieDB")
QuestieCompat.NQuestieReviewedLevelRevision = 6
local plan = {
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
local function equal(a,b)
    if a == b then return true end
    if type(a) ~= "table" or type(b) ~= "table" then return false end
    for k,v in pairs(a) do if not equal(v,b[k]) then return false end end
    for k in pairs(b) do if a[k] == nil then return false end end
    return true
end
local function absent(v)
    return v == nil or (type(v) == "table" and next(v) == nil)
end
local function matches(db,k,v,old)
    if old == nil then
        return absent(v) or (db == "itemData" and k == 5 and v == 0)
    end
    return equal(v,old)
end
local function copy(v)
    if type(v) ~= "table" then return v end
    local result = {}
    for k,x in pairs(v) do result[k]=copy(x) end
    return result
end
local function build(db)
    local changes, data = {}, QuestieDB[db]
    if type(data) ~= "table" then return changes end
    for id, spec in pairs(plan[db]) do
        local row = data[id]
        local valid = type(row) == "table" and row[1] == spec.name
        if valid and db == "questData" and spec.fields[13] then
            valid = absent(row[12])
        end
        if valid then
            for k, field in pairs(spec.fields) do
                if not matches(db,k,row[k],field.old) then valid=false; break end
            end
        end
        if valid then
            local fields = {}
            for k, field in pairs(spec.fields) do fields[k]=copy(field.new) end
            changes[id]=fields
        end
    end
    return changes
end
-- Guard each database's expected key schema before registration.
local q,n,i=QuestieDB.questKeys,QuestieDB.npcKeys,QuestieDB.itemKeys
assert(q.name==1 and q.startedBy==2 and q.finishedBy==3 and q.preQuestGroup==12 and q.preQuestSingle==13
    and n.name==1 and n.questStarts==10 and n.questEnds==11 and i.name==1 and i.startQuest==5,
    "N-Questie Onyxia relationship schema changed")
for _, db in ipairs({"questData","npcData","itemData"}) do
    local name=db
    QuestieCompat.RegisterCorrection(name,function() return build(name) end)
end
