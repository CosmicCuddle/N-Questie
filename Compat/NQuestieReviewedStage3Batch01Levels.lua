-- N-Questie Stage 3, owner-approved correction batches 01 through 04 (19 Dec 2026).
-- Only existing quest minimum/nominal levels; no other field changes.
if not (QuestieCompat and QuestieCompat.Is335 and QuestieCompat.RegisterCorrection) then return end
local QuestieDB = QuestieLoader:ImportModule("QuestieDB")
QuestieCompat.NQuestieReviewedLevelRevision = 4
local verifiedLevels = {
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
QuestieCompat.RegisterCorrection("questData", function()
    local keys, data = QuestieDB.questKeys, QuestieDB.questData
    local changes = {}
    if type(data) ~= "table" then return changes end
    for id, v in pairs(verifiedLevels) do
        local row = data[id]
        if type(row) == "table" and row[keys.name] == v[5]
            and row[keys.requiredLevel] == v[1] and row[keys.questLevel] == v[2] then
            local fields = {}
            if v[1] ~= v[3] then fields[keys.requiredLevel] = v[3] end
            if v[2] ~= v[4] then fields[keys.questLevel] = v[4] end
            if next(fields) then changes[id] = fields end
        end
    end
    return changes
end)
