-- Owner-approved raid prerequisite batch 01 (19 Dec 2026).
-- IP naxx40_quests.sql requires quest 9233 for quests 9234–9246.
-- No visibility, class, reputation, item or other field changes.
if not (QuestieCompat and QuestieCompat.Is335 and QuestieCompat.RegisterCorrection) then return end
local QuestieDB = QuestieLoader:ImportModule("QuestieDB")
-- Reuse the existing reviewed-data cache generation (legacy field name).
QuestieCompat.NQuestieReviewedLevelRevision = 5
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
local function absent(v)
    return v == nil or (type(v) == "table" and next(v) == nil)
end
QuestieCompat.RegisterCorrection("questData", function()
    local keys, data = QuestieDB.questKeys, QuestieDB.questData
    local changes = {}
    if type(data) ~= "table" then return changes end
    local parent = data[9233]
    if type(parent) ~= "table" or parent[keys.name] ~= "Omarion's Handbook" then return changes end
    for id, name in pairs(names) do
        local row = data[id]
        if type(row) == "table" and row[keys.name] == name
            and row[keys.requiredLevel] == 60 and row[keys.questLevel] == 60
            and absent(row[keys.preQuestSingle]) and absent(row[keys.preQuestGroup]) then
            changes[id] = {[keys.preQuestSingle] = {9233}}
        end
    end
    return changes
end)
