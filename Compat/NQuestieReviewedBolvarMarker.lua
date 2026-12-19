-- Owner-approved map-marker batch 01: Bolvar only, two fields.
-- Stormwind position verified from IP quest_the_masquerade.sql and client WorldMapArea.dbc.
if not (QuestieCompat and QuestieCompat.Is335 and QuestieCompat.RegisterCorrection) then return end
local db=QuestieLoader:ImportModule("QuestieDB")
local k=db.npcKeys
assert(k.name==1 and k.spawns==7 and k.zoneID==9,"N-Questie Bolvar NPC schema changed")
QuestieCompat.NQuestieReviewedLevelRevision=7
QuestieCompat.RegisterCorrection("npcData",function()
    local row=type(db.npcData)=="table" and db.npcData[1748]
    if type(row)~="table" or row[k.name]~="Highlord Bolvar Fordragon"
        or row[k.zoneID]~=0
        or (row[k.spawns]~=nil and (type(row[k.spawns])~="table" or next(row[k.spawns])~=nil)) then
        return {}
    end
    return {[1748]={[k.spawns]={[1519]={{80.18,38.78}}},[k.zoneID]=1519}}
end)
