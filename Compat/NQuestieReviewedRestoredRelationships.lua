-- Owner-approved selected world metadata corrections. No objective or blacklist changes.
if not (QuestieCompat and QuestieCompat.Is335 and QuestieCompat.RegisterCorrection) then return end
local db=QuestieLoader:ImportModule("QuestieDB")
local q,n=db.questKeys,db.npcKeys
assert(q.name==1 and q.startedBy==2 and q.specialFlags==24 and n.questStarts==10,
    "N-Questie restored relationship schema changed")
QuestieCompat.NQuestieReviewedLevelRevision=8
local function equal(a,b)
    if a==b then return true end
    if type(a)~="table" or type(b)~="table" then return false end
    for k,v in pairs(a) do if not equal(v,b[k]) then return false end end
    for k in pairs(b) do if a[k]==nil then return false end end
    return true
end
local function absent(v) return v==nil or (type(v)=="table" and not next(v)) end
local korrak={
    [7181]={name="The Legend of Korrak",npc=13840},
    [7202]={name="Korrak the Bloodrager",npc=13841}
}
QuestieCompat.RegisterCorrection("questData",function()
    local out={}
    for id,spec in pairs(korrak) do
        local row=db.questData and db.questData[id]
        if type(row)=="table" and row[q.name]==spec.name
            and (absent(row[q.startedBy]) or equal(row[q.startedBy],{{spec.npc}}))
            and equal(row[q.finishedBy],{{spec.npc}})
            and (row[q.specialFlags]==0 or row[q.specialFlags]==1) then
            local fields={}
            if absent(row[q.startedBy]) then fields[q.startedBy]={{spec.npc}} end
            if row[q.specialFlags]==1 then fields[q.specialFlags]=0 end
            if next(fields) then out[id]=fields end
        end
    end
    local row=db.questData and db.questData[9681]
    if type(row)=="table" and row[q.name]=="A Study in Power"
        and equal(row[q.startedBy],{{17717,17718}}) and equal(row[q.finishedBy],{{17718}}) then
        out[9681]={[q.startedBy]={{17717}}}
    end
    return out
end)
local function dense(v)
    if v==nil then return {} end
    if type(v)~="table" or #v>255 then return nil end
    local copy,count={},0
    for k,id in pairs(v) do
        if type(k)~="number" or k<1 or k>#v or k~=math.floor(k)
            or type(id)~="number" or id<1 or id>16777215 or id~=math.floor(id) then return nil end
        count=count+1;copy[k]=id
    end
    if count~=#v then return nil end
    return copy
end
QuestieCompat.RegisterCorrection("npcData",function()
    local out={}
    for id,spec in pairs(korrak) do
        local row=db.npcData and db.npcData[spec.npc]
        local quest=db.questData and db.questData[id]
        if type(row)=="table" and type(quest)=="table" and quest[q.name]==spec.name
            and (absent(quest[q.startedBy]) or equal(quest[q.startedBy],{{spec.npc}}))
            and equal(quest[q.finishedBy],{{spec.npc}}) then
            local starts=dense(row[n.questStarts])
            if starts then
                local found=false
                for _,v in ipairs(starts) do if v==id then found=true end end
                if not found and #starts<255 then
                    starts[#starts+1]=id;out[spec.npc]={[n.questStarts]=starts}
                end
            end
        end
    end
    local row=db.npcData and db.npcData[17718]
    local quest=db.questData and db.questData[9681]
    if type(row)=="table" and type(quest)=="table" and quest[q.name]=="A Study in Power"
        and (equal(quest[q.startedBy],{{17717,17718}}) or equal(quest[q.startedBy],{{17717}}))
        and equal(quest[q.finishedBy],{{17718}}) then
        local starts=dense(row[n.questStarts])
        if starts then
            local keep,found={},false
            for _,id in ipairs(starts) do if id==9681 then found=true else keep[#keep+1]=id end end
            if found then out[17718]={[n.questStarts]=keep} end
        end
    end
    return out
end)
