-- N-Questie M0: effective Questie database validation for WoW 3.3.5a.
--
-- Loads the public WotLK Questie database through Questie-335.toc as a
-- 3.3.5a client (build 12340, interface 30300), runs the real
-- QuestieCorrections:Initialize() including QuestieCompat.LoadCorrections
-- and the N-Questie correction callbacks, then compiles the database.
--
-- It asserts the approved N-Questie corrections and checks that no other
-- quest/npc/object/item record field changed while the N-Questie callbacks
-- ran. Exit code 0 = all checks passed, 1 = any failure.
--
-- Usage (repository root):  lua5.1 cli/validate-335.lua
-- Optional environment:
--   NQ_VALIDATE_FIXTURE=<file>  synthetic fault injection (tests/fixtures/validate335)
--   NQ_VALIDATE_SKIP_COMPILE=1  stop after the correction checks (faster)
-- Optional M2.2 effective export (off unless NQ_EXPORT_EFFECTIVE_OUT is set):
--   NQ_EXPORT_EFFECTIVE_OUT=/abs/dir/file.lua  output (outside the checkout or private/)
--   NQ_EXPORT_QUESTS="1203,2001"               explicit quest IDs, or
--   NQ_EXPORT_SELECTION=/abs/input.lua          IDs from a validated nq-m2-input file
--   NQ_EXPORT_FORCE=1                           replace an existing output file
-- Optional M2.2 coverage report (read-only, all quests; not an export):
--   NQ_COVERAGE_MANIFEST_OUT=/abs/private/m.lua per-quest manifest (private paths only)
--   NQ_COVERAGE_AGGREGATE_OUT=/abs/agg.txt      optional aggregate copy (counts only)
-- The export runs only after every M0 check has passed, needs a clean git
-- checkout and NQ_VALIDATE_EXPECT_LEVEL_COUNT, and never changes the checks.
-- No private server data is read. Without the export option nothing is written.
require("cli.dump")

WOW_PROJECT_ID = 11
WOW_PROJECT_CLASSIC = 2
WOW_PROJECT_BURNING_CRUSADE_CLASSIC = 5
WOW_PROJECT_WRATH_CLASSIC = 11
WOW_PROJECT_MAINLINE = 1

QUEST_MONSTERS_KILLED = "QUEST_MONSTERS_KILLED"
QUEST_ITEMS_NEEDED = "QUEST_ITEMS_NEEDED"
QUEST_OBJECTS_FOUND = "QUEST_OBJECTS_FOUND"
ERR_QUEST_ACCEPTED_S = "ERR_QUEST_ACCEPTED_S"
ERR_QUEST_COMPLETE_S = "ERR_QUEST_COMPLETE_S"

tremove = table.remove
tinsert = table.insert

local _EmptyDummyFunction = function() end
local _TableDummyFunction = function() return {} end

coroutine.yield = _EmptyDummyFunction -- no need to yield in the cli (TODO: maybe find a less hacky fix)
mod = function(a, b)
    return a % b
end
bit = require("bit32")
hooksecurefunc = _EmptyDummyFunction
GetBuildInfo = function()
    return "3.3.5", "12340", "Jun 24 2010", 30300
end
GetAddOnInfo = function()
    return "Questie", "|cFFFFFFFFQuestie|r|cFF00FF00 v6.3.9 (TBC B2)|r", "A standalone Classic QuestHelper", true, "INSECURE", false
end
-- Values mirror Questie-335.toc so the 3.3.5a code paths are selected.
GetAddOnMetadata = function(_, field)
    if field == "X-WOW_PROJECT_ID" then return "11" end
    return "9.5.1.1"
end
GetTime = function()
    return os.time(os.date("!*t")) - 1616930000 -- convert unix time to wow time (actually accurate)
end
IsAddOnLoaded = function() return false, true end
UnitFactionGroup = function()
    return arg[1] or "Horde"
end
UnitClass = function()
    return "Druid", "DRUID", 11
end
UnitLevel = function()
    return 60
end
GetLocale = function()
    return "enUS"
end
GetQuestGreenRange = function()
    return 10
end
UnitName = function()
    return "QuestieNPC"
end
LibStub = {
    NewLibrary = _EmptyDummyFunction,
    GetLibrary = _TableDummyFunction,
}
setmetatable(LibStub, { __call = function(_, ...)
    return {NewAddon = _TableDummyFunction, New = _TableDummyFunction }
end})
StaticPopupDialogs = {}

CreateFrame = function()
    return {
        Show = _EmptyDummyFunction,
        SetScript = _EmptyDummyFunction,
        RegisterEvent = _EmptyDummyFunction,
    }
end
C_QuestLog = {}
C_Timer = {
    After = function(_, f)
        f()
    end,
    NewTicker = function(_, f, times)
        if times then
            for _=1,times do
                f()
            end
        else
            -- hack
            local finished = false
            QuestieLoader:ImportModule("DBCompiler").ticker = {
                Cancel = function()
                    finished = true
                end
            }
            while not finished do
                f()
            end
        end
    end
}
C_Seasons = {
    HasActiveSeason = function() return false end,
}

ItemRefTooltip = {
    SetHyperlink = _EmptyDummyFunction,
    IsShown = _EmptyDummyFunction,
    SetOwner = _EmptyDummyFunction,
    Show = _EmptyDummyFunction,
    Hide = _EmptyDummyFunction,
    AddLine = _EmptyDummyFunction,
    HookScript = _EmptyDummyFunction,
}

C_Map = {}

-- WoW addon namespace
local addonName = "Questie"
local addonTable = {}


local function print(text)
    io.stderr:write(tostring(text) .. "\n")
end

-------------------------------------------------------------------------------
-- Expectations (public, curated values from PR #2, #6 and #7)
-------------------------------------------------------------------------------
local QK = { name = 1, startedBy = 2, finishedBy = 3, requiredLevel = 4, questLevel = 5,
             requiredRaces = 6, objectivesText = 8, objectives = 10, preQuestGroup = 12,
             preQuestSingle = 13, exclusiveTo = 16, zoneOrSort = 17, questFlags = 23, specialFlags = 24 }

-- questId = {before requiredLevel, before questLevel, after requiredLevel, after questLevel, source}
-- Each quest has its own expected values (no shared fixtures).
local LEVEL_CORRECTIONS = {
    -- PR #7: Dustwallow Marsh (Compat/NQuestieReviewedQuestLevelCorrections.lua)
    [1166] = {37, 41, 38, 43, "PR #7"},
    [1168] = {37, 41, 38, 43, "PR #7"},
    [1169] = {37, 41, 38, 43, "PR #7"},
    [1170] = {37, 41, 38, 43, "PR #7"},
    [1171] = {37, 41, 38, 43, "PR #7"},
    [1172] = {37, 41, 38, 45, "PR #7"},
    [1205] = {35, 41, 35, 45, "PR #7"},
    [1252] = {30, 35, 30, 40, "PR #7"},
}
-- PR #8: early-zone quests (Compat/NQuestieReviewedEarlyQuestLevels.lua).
-- Only asserted when that module is part of the TOC being validated.
local EARLY_LEVEL_CORRECTIONS = {
    [98]   = {22, 32, 22, 35, "PR #8"},
    [126]  = {15, 21, 15, 25, "PR #8"},
    [169]  = {11, 26, 15, 26, "PR #8"},
    [180]  = {11, 26, 15, 26, "PR #8"},
    [249]  = {20, 26, 20, 27, "PR #8"},
    [256]  = {9, 22, 17, 22, "PR #8"},
    [304]  = {26, 31, 26, 34, "PR #8"},
    [398]  = {4, 10, 6, 10, "PR #8"},
    [442]  = {10, 20, 10, 24, "PR #8"},
    [895]  = {9, 16, 11, 16, "PR #8"},
    [6284] = {12, 21, 15, 21, "PR #8"},
}
do
    local toc = io.open("Questie-335.toc", "r")
    local text = toc and toc:read("*a") or ""
    if toc then toc:close() end
    if text:find("Compat\\NQuestieReviewedEarlyQuestLevels.lua", 1, true) then
        for id, v in pairs(EARLY_LEVEL_CORRECTIONS) do LEVEL_CORRECTIONS[id] = v end
    end
    -- PR #13: Mor'Ladim (Duskwood) and Nek'rosh (Wetlands) source-reviewed
    -- numeric changes. Keep these independently asserted and field-limited.
    -- The inherited TBC correction for quest 225 is requiredLevel=25.
    local CLASSIC_CHAIN_LEVEL_CORRECTIONS = {
        [225] = {25, 30, 28, 35, "PR #13"},
        [227] = {25, 30, 28, 35, "PR #13"},
        [228] = {25, 30, 28, 35, "PR #13"},
        [229] = {25, 30, 28, 35, "PR #13"},
        [231] = {25, 30, 28, 35, "PR #13"},
        [473] = {23, 26, 23, 28, "PR #13"},
        [464] = {23, 26, 23, 28, "PR #13"},
        [465] = {23, 26, 23, 31, "PR #13"},
        [474] = {23, 26, 23, 32, "PR #13"},
    }
    if text:find("Compat\\NQuestieReviewedClassicChainLevels.lua", 1, true) then
        for id, v in pairs(CLASSIC_CHAIN_LEVEL_CORRECTIONS) do
            assert(LEVEL_CORRECTIONS[id] == nil, "duplicate approved level quest " .. id)
            LEVEL_CORRECTIONS[id] = v
        end
    end
end

-- Stage 3 batches 01 through 04: preserve the independent 28-correction baseline.
do
    local toc = assert(io.open("Questie-335.toc", "r"))
    local tocText = toc:read("*a")
    toc:close()
    if tocText:find("Compat\\NQuestieReviewedStage3Batch01Levels.lua", 1, true) then
        local batch = {
        [567] = {17, 28, 19, 28, "Stage 3 batch 01"},
        [684] = {29, 39, 30, 39, "Stage 3 batch 01"},
        [685] = {29, 40, 30, 40, "Stage 3 batch 01"},
        [1102] = {23, 27, 29, 34, "Stage 3 batch 01"},
        [2781] = {38, 46, 39, 46, "Stage 3 batch 01"},
        [2875] = {38, 45, 40, 45, "Stage 3 batch 01"},
        [3341] = {33, 37, 37, 42, "Stage 3 batch 01"},
        [3636] = {32, 37, 39, 42, "Stage 3 batch 01"},
        [5147] = {20, 29, 25, 29, "Stage 3 batch 01"},
        [5501] = {29, 32, 33, 39, "Stage 3 batch 01"},
        [7703] = {56, 60, 60, 60, "Stage 3 batch 01"},
        [7861] = {44, 51, 46, 51, "Stage 3 batch 01"},
        [7862] = {44, 51, 46, 51, "Stage 3 batch 01"},
        [604] = {37, 42, 37, 43, "Stage 3 batch 02"},
        [608] = {37, 42, 37, 45, "Stage 3 batch 02"},
        [4082] = {48, 54, 50, 54, "Stage 3 batch 02"},
        [7877] = {56, 60, 57, 60, "Stage 3 batch 02"},
        [594] = {42, 42, 45, 45, "Stage 3 batch 03"},
        [630] = {42, 42, 45, 51, "Stage 3 batch 03"},
        [1100] = {23, 27, 29, 34, "Stage 3 batch 03"},
        [1101] = {23, 27, 29, 34, "Stage 3 batch 03"},
        [3181] = {40, 43, 40, 48, "Stage 3 batch 03"},
        [3182] = {40, 43, 40, 48, "Stage 3 batch 03"},
        [3201] = {40, 43, 40, 48, "Stage 3 batch 03"},
        [8424] = {50, 52, 50, 53, "Stage 3 batch 03"},
        [3367] = {40, 46, 40, 48, "Stage 3 batch 04"},
        [3368] = {40, 46, 40, 48, "Stage 3 batch 04"},
        [3371] = {40, 46, 40, 55, "Stage 3 batch 04"},
        [3372] = {40, 46, 40, 52, "Stage 3 batch 04"},
        [3566] = {40, 46, 40, 52, "Stage 3 batch 04"},
        }
        for id, v in pairs(batch) do
            assert(LEVEL_CORRECTIONS[id] == nil, "duplicate approved level quest "..id)
            LEVEL_CORRECTIONS[id] = v
        end
    end
end

local RAID_PREREQUISITES = {}
do
    local toc = assert(io.open("Questie-335.toc", "r"))
    local tocText = toc:read("*a")
    toc:close()
    if tocText:find("Compat\\NQuestieReviewedRaidPrerequisites.lua",1,true) then
        RAID_PREREQUISITES = {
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
    end
end

local ONYXIA_RELATIONSHIPS = {}
do
    local toc=assert(io.open("Questie-335.toc","r"))
    local tocText=toc:read("*a");toc:close()
    if tocText:find("Compat\\NQuestieReviewedOnyxiaRelationships.lua",1,true) then
        ONYXIA_RELATIONSHIPS = {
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
    end
end

local BOLVAR_MARKER=false
do
    local toc=assert(io.open("Questie-335.toc","r"))
    local tocText=toc:read("*a");toc:close()
    BOLVAR_MARKER=tocText:find("Compat\\NQuestieReviewedBolvarMarker.lua",1,true)~=nil
end
local RESTORED_RELATIONSHIPS=false
do
    local f=assert(io.open("Questie-335.toc","r"))
    RESTORED_RELATIONSHIPS=f:read("*a"):find("Compat\\NQuestieReviewedRestoredRelationships.lua",1,true)~=nil
    f:close()
end
-- Positive test-only placement fixture. Existing export guards refuse all
-- fixture executions, so synthetic marker data cannot enter an export.
local PLR_FIXTURE=os.getenv("NQ_VALIDATE_FIXTURE")=="tests/fixtures/plainsrunning_local_point.lua"
local PLR_IDS={91000,91001,91002,91003,91004,91005,91006,91007,91008,91100}
-- Allow-list of (database, id, field) that the N-Questie callbacks may change.
-- field "*" = whole record may be new (custom quest).
local ALLOWED = {
    -- Gate10: quests 1207-1209 and their provisioned sources (Compat loader batch).
    questData = { [2001] = "*", [1207] = "*", [1208] = "*", [1209] = "*",
        [1203] = { [QK.objectivesText] = true, [QK.objectives] = true } },
    npcData = { [2121] = { [10] = true, [11] = true }, -- questStarts / questEnds
        [1209] = "*", [3506] = "*", [3526] = "*", [3677] = "*",
        [3393] = { [6] = true } }, -- reviewed rank only
    objectData = { [2013] = "*" },
    itemData = { [160] = "*", [161] = "*", [162] = "*", [166] = "*", [167] = "*" },
}
if RESTORED_RELATIONSHIPS then
    ALLOWED.questData[7181]={[QK.startedBy]=true,[QK.specialFlags]=true}
    ALLOWED.questData[7202]={[QK.startedBy]=true,[QK.specialFlags]=true}
    ALLOWED.questData[9681]={[QK.startedBy]=true}
    for _,id in ipairs({13840,13841,17718}) do ALLOWED.npcData[id]={[10]=true} end
end
-- The positive restoration fixture is explicitly test-only. Export and
-- coverage paths already reject all NQ_VALIDATE_FIXTURE executions.
local RESTORED_ACTIVE=false
do
    local f=assert(io.open("Questie-335.toc","r"))
    RESTORED_ACTIVE=f:read("*a"):find("NQuestieProgressionRestoredBloodKnight.lua",1,true)~=nil
    f:close()
end
local RESTORED_CANDIDATE=not RESTORED_ACTIVE and os.getenv("NQ_VALIDATE_FIXTURE")=="tests/fixtures/restored_blood_knight_candidate.lua"
-- Allow-list only the level fields that actually change.
for id, v in pairs(LEVEL_CORRECTIONS) do
    local f = {}
    if v[1] ~= v[3] then f[QK.requiredLevel] = true end
    if v[2] ~= v[4] then f[QK.questLevel] = true end
    ALLOWED.questData[id] = f
end
for id in pairs(RAID_PREREQUISITES) do
    assert(ALLOWED.questData[id] == nil, "overlapping raid correction "..id)
    ALLOWED.questData[id] = {[QK.preQuestSingle]=true}
end
for db,rows in pairs(ONYXIA_RELATIONSHIPS) do
    for id,spec in pairs(rows) do
        assert(ALLOWED[db][id]==nil,"overlapping Onyxia record "..id)
        local fields={};for k in pairs(spec.fields) do fields[k]=true end
        ALLOWED[db][id]=fields
    end
end
if BOLVAR_MARKER then
    local fields=ALLOWED.npcData[1748] or {}
    assert(not fields[7] and not fields[9],"overlapping Bolvar correction")
    fields[7],fields[9]=true,true
    ALLOWED.npcData[1748]=fields
end

if RESTORED_ACTIVE or RESTORED_CANDIDATE then
    assert(not ALLOWED.questData[109681] and not ALLOWED.questData[109684])
    ALLOWED.questData[109681]="*"
    ALLOWED.questData[109684]="*"
    local fields=ALLOWED.questData[9685] or {}
    assert(not fields[QK.preQuestSingle])
    fields[QK.preQuestSingle]=true;ALLOWED.questData[9685]=fields
    for _,id in ipairs({17717,17718}) do
        local f=ALLOWED.npcData[id] or {}
        f[10],f[11]=true,true;ALLOWED.npcData[id]=f
    end
end

if PLR_FIXTURE then
    for _,id in ipairs(PLR_IDS) do
        assert(not ALLOWED.questData[id],"overlapping Plainsrunning quest "..id)
        ALLOWED.questData[id]="*"
    end
    assert(not ALLOWED.npcData[91000])
    ALLOWED.npcData[91000]="*"
    for _,id in ipairs({3057,3690,7875,11823,10428}) do
        local fields=ALLOWED.npcData[id] or {}
        assert(type(fields)=="table")
        fields[10],fields[11]=true,true
        ALLOWED.npcData[id]=fields
    end
    for _,id in ipairs({91000,91001,91002}) do
        assert(not ALLOWED.itemData[id])
        ALLOWED.itemData[id]="*"
    end
end

-------------------------------------------------------------------------------
-- Deterministic serialisation and hash (Lua 5.1, no bit library needed)
-------------------------------------------------------------------------------
local function sortKeys(a, b)
    local ta, tb = type(a), type(b)
    if ta ~= tb then return ta < tb end
    if ta == "number" or ta == "string" then return a < b end
    return tostring(a) < tostring(b)
end

local function serialize(v, out)
    local t = type(v)
    if t == "table" then
        local keys = {}
        for k in pairs(v) do keys[#keys + 1] = k end
        table.sort(keys, sortKeys)
        out[#out + 1] = "{"
        for i = 1, #keys do
            local k = keys[i]
            out[#out + 1] = (type(k) == "number" and string.format("%.17g", k) or ("s" .. tostring(k))) .. "="
            serialize(v[k], out)
            out[#out + 1] = ","
        end
        out[#out + 1] = "}"
    elseif t == "number" then
        out[#out + 1] = string.format("%.17g", v)
    elseif t == "string" then
        out[#out + 1] = string.format("%q", v)
    else
        out[#out + 1] = tostring(v)
    end
end

local function ser(v)
    local out = {}
    serialize(v, out)
    return table.concat(out)
end

-- The compiler stores absent ints as 0 and absent lists as {} (or nil).
-- Normalise both sides so only real value differences remain.
local function normalize(v)
    if v == 0 then return nil end
    if type(v) ~= "table" then return v end
    local out, any = {}, false
    for k, x in pairs(v) do
        local n = normalize(x)
        if n ~= nil then out[k] = n; any = true end
    end
    return any and out or nil
end

local COMPILED_KEYS = { "requiredLevel", "questLevel", "preQuestSingle", "preQuestGroup",
                        "exclusiveTo", "nextQuestInChain", "parentQuest", "startedBy", "finishedBy" }

-- 32-bit polynomial rolling hash over a string, exact in Lua 5.1 doubles.
local function hashString(s, h)
    h = h or 5381
    local byte = string.byte
    for i = 1, #s, 64 do
        local chunk = { byte(s, i, i + 63) }
        for j = 1, #chunk do
            h = (h * 33 + chunk[j]) % 4294967296
        end
    end
    return h
end

-- Snapshot: id -> field -> serialised value
local function snapshot(db)
    local snap = {}
    for id, record in pairs(db) do
        local fields = {}
        if type(record) == "table" then
            for field, value in pairs(record) do fields[field] = ser(value) end
        else
            fields["<non-table>"] = ser(record)
        end
        snap[id] = fields
    end
    return snap
end

local function digest(snap)
    local ids = {}
    for id in pairs(snap) do ids[#ids + 1] = id end
    table.sort(ids, sortKeys)
    local h = 5381
    for _, id in ipairs(ids) do
        local fields, fkeys = snap[id], {}
        for f in pairs(fields) do fkeys[#fkeys + 1] = f end
        table.sort(fkeys, sortKeys)
        h = hashString(tostring(id), h)
        for _, f in ipairs(fkeys) do
            h = hashString(tostring(f) .. "=" .. fields[f], h)
        end
    end
    return string.format("%08x", h), #ids
end

-------------------------------------------------------------------------------
-- Result tracking
-------------------------------------------------------------------------------
local failures, passes = {}, 0
local function check(cond, message)
    if cond then
        passes = passes + 1
    else
        failures[#failures + 1] = message
        print("\27[31mFAIL\27[0m " .. message)
    end
end

-------------------------------------------------------------------------------
-- TOC loader (Questie-335.toc), with QuestieCompat registry from Compat.lua
-------------------------------------------------------------------------------
local currentFile
local snapshots = { before = {}, after = {} }
local nqCallbacks = 0

-- Load the correction/blacklist registry section of Compat/Compat.lua verbatim.
-- The full Compat.lua needs a live client UI; only this section is needed.
local function loadCompatRegistry()
    local f = assert(io.open("Compat/Compat.lua", "r"))
    local src = f:read("*a")
    f:close()
    local s = src:find("local correctionsRegistry = {}", 1, true)
    local e = src:find("function QuestieCompat:ADDON_LOADED", 1, true)
    assert(s and e and e > s, "could not locate the correction registry in Compat/Compat.lua")
    local chunk = 'local QuestieDB = QuestieLoader:ImportModule("QuestieDB")\n' ..
                  'local QuestieCorrections = QuestieLoader:ImportModule("QuestieCorrections")\n' ..
                  src:sub(s, e - 1)
    assert(loadstring(chunk, "=Compat/Compat.lua (registry section)"))()

    -- Instrument registrations made by N-Questie files: snapshot each database
    -- immediately before the first N-Questie callback for it runs.
    local register = QuestieCompat.RegisterCorrection
    QuestieCompat.RegisterCorrection = function(dbName, callback)
        -- The inherited compatibility NPC rename may run after a custom
        -- callback has already provisioned sources. Account for only that
        -- exact inherited result in the early baseline, not as an allowed
        -- custom change. Assert the custom callback has not altered it.
        if PLR_FIXTURE and currentFile=="Compat/Corrections.lua" and dbName=="npcData" then
            return register(dbName,function()
                local result=callback()
                local early=snapshots.before.npcData
                if early then
                    local db=QuestieLoader:ImportModule("QuestieDB")
                    local key=db.npcKeys.name
                    local row=early[27575]
                    local current=db.npcData[27575]
                    local patch=result[27575]
                    check(row and current and row[key]==ser(current[key]),
                        "inherited NPC name unchanged before compatibility correction")
                    check(type(patch)=="table" and patch[key]=="Lord Afrasastrasz"
                        and next(patch,key)==nil and next(patch)==key and next(result)==27575
                        and next(result,27575)==nil,"exact inherited NPC name correction")
                    if row and patch and patch[key]=="Lord Afrasastrasz" then
                        row[key]=ser(patch[key])
                    end
                end
                return result
            end)
        end
        if currentFile and currentFile:find("^Compat/NQuestie") then
            nqCallbacks = nqCallbacks + 1
            local wrapped = function()
                local QuestieDB = QuestieLoader:ImportModule("QuestieDB")
                -- Loader admission can provision NPC, item and object rows
                -- while handling ANY registered correction. Capture the NPC
                -- source table at this first boundary as well; otherwise the
                -- direct insert can precede the later NPC callback snapshot.
                local earlyTables = PLR_FIXTURE and { "npcData", "objectData", "itemData" } or { "objectData", "itemData" }
                for _, other in ipairs(earlyTables) do
                    if not snapshots.before[other] and type(QuestieDB[other]) == "table" then
                        snapshots.before[other] = snapshot(QuestieDB[other])
                    end
                end
                if not snapshots.before[dbName] then
                    snapshots.before[dbName] = snapshot(QuestieDB[dbName])
                    if dbName == "questData" and type(QuestieDB.questData[1203]) == "table" then
                        snapshots.orig1203Objectives = QuestieDB.questData[1203][QK.objectives]
                        snapshots.orig1203ObjectivesSer = ser(snapshots.orig1203Objectives)
                    end
                end
                local result = callback()
                if type(result) ~= "table" then
                    check(false, "N-Questie " .. dbName .. " correction returned " .. type(result) .. ", expected table")
                    return {}
                end
                return result
            end
            return register(dbName, wrapped)
        end
        return register(dbName, callback)
    end
end

local loadErrors = {}
local loadedFiles = {}
local function loadTOC(file)
    local rfile = assert(io.open(file, "r"))
    for line in rfile:lines() do
        if string.len(line) > 1 and string.byte(line, 1) ~= 35 and (not string.find(line, ".xml")) then
            line = line:gsub("\\", "/"):gsub("%s+", "")
            currentFile = line
            local chunk, loadErr = loadfile(line)
            local ok, err = false, loadErr
            if chunk then ok, err = pcall(chunk, "Questie", {}) end
            if not ok then loadErrors[line] = tostring(err) else loadedFiles[#loadedFiles + 1] = line end
            if PLR_FIXTURE and line=="Compat/NQuestiePlainsrunningLocal.lua" and ok then
                QuestieCompat.NQuestiePlainsrunningLocalPoint=assert(loadfile("tests/fixtures/plainsrunning_local_point.lua"))()
            end
            if line == "Modules/QuestieCompat.lua" then
                loadCompatRegistry()
                currentFile = "Compat/Corrections.lua"
                local cok, cerr = pcall(dofile, "Compat/Corrections.lua")
                if not cok then loadErrors["Compat/Corrections.lua"] = tostring(cerr) end
            end
        end
    end
    rfile:close()
    currentFile = nil
end

-------------------------------------------------------------------------------
-- Main
-------------------------------------------------------------------------------
-- 1.2.0: kill-credit ordering protection (killCreditObjectiveFirst refusal,
-- KILLCREDIT_FIRST_REORDER coverage reason).
-- 1.3.0: Stage A2 opt-in nq-m2-effective v2 export mode
-- (NQ_EXPORT_SCHEMA_VERSION=2 + NQ_EXPORT_V2_OUT). Pinned by tests; bump with care.
local HARNESS_VERSION = "1.3.0"

-- M2.2 export options. Parsed and checked before M0 runs; nil when off.
local function exportOptions()
    local out = os.getenv("NQ_EXPORT_EFFECTIVE_OUT")
    local ids, sel = os.getenv("NQ_EXPORT_QUESTS"), os.getenv("NQ_EXPORT_SELECTION")
    if (out == nil or out == "") then
        if (ids and ids ~= "") or (sel and sel ~= "") then
            return nil, { "export: NQ_EXPORT_QUESTS/NQ_EXPORT_SELECTION given without NQ_EXPORT_EFFECTIVE_OUT" }
        end
        return false
    end
    local errs = {}
    local Export = dofile("tools/validation/EffectiveExport.lua")
    local root = io.popen("pwd -P"):read("*l")
    if (ids and ids ~= "") == (sel and sel ~= "") then
        errs[#errs + 1] = "export: give exactly one of NQ_EXPORT_QUESTS or NQ_EXPORT_SELECTION"
    end
    if os.getenv("NQ_VALIDATE_FIXTURE") and os.getenv("NQ_VALIDATE_FIXTURE") ~= "" then
        errs[#errs + 1] = "export: not allowed together with NQ_VALIDATE_FIXTURE"
    end
    if os.getenv("NQ_VALIDATE_SKIP_COMPILE") == "1" then
        errs[#errs + 1] = "export: needs the compiled database (unset NQ_VALIDATE_SKIP_COMPILE)"
    end
    if not tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or "") then
        errs[#errs + 1] = "export: NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set so the correction count is asserted"
    end
    local list
    if ids and ids ~= "" then
        local e; list, e = Export.ParseIdList(ids)
        for _, x in ipairs(e or {}) do errs[#errs + 1] = "export: " .. x end
    elseif sel and sel ~= "" then
        local Input = dofile("tools/validation/InputSchema.lua")
        local doc, e = Input.LoadFile(sel, root)
        if not doc then
            for _, x in ipairs(e) do errs[#errs + 1] = "export: selection file: " .. x end
        else
            list = {}
            for _, r in ipairs(doc.quests) do list[#list + 1] = r.ID end
        end
    end
    if list then
        local _, e = Export.CheckSelection(list)
        for _, x in ipairs(e or {}) do errs[#errs + 1] = "export: " .. x end
    end
    local Writer = dofile("tools/validation/SafeWrite.lua")
    local dest, why = Writer.CheckDestination(out, root)
    if not dest then errs[#errs + 1] = "export: " .. why end
    if #errs > 0 then return nil, errs end
    return { out = out, ids = list, root = root, force = os.getenv("NQ_EXPORT_FORCE") == "1" }
end

-- Runtime facts the exporter needs besides the compiled records. Fail closed:
-- without the killCreditObjectiveFirst set, order loss could go unnoticed.
local function exportContext()
    local QC = QuestieLoader:ImportModule("QuestieCorrections")
    local kcf = QC and QC.killCreditObjectiveFirst
    if type(kcf) ~= "table" or next(kcf) == nil then
        return nil, "export: QuestieCorrections.killCreditObjectiveFirst missing or empty; refusing (order check impossible)"
    end
    return { killCreditFirst = kcf }
end

-- M2.2 coverage / preflight options (read-only report over ALL compiled
-- quests; never an export). Checked before M0; nil on error, false when off.
local function coverageOptions()
    local man, agg = os.getenv("NQ_COVERAGE_MANIFEST_OUT"), os.getenv("NQ_COVERAGE_AGGREGATE_OUT")
    if man == nil or man == "" then
        if agg and agg ~= "" then return nil, { "coverage: NQ_COVERAGE_AGGREGATE_OUT given without NQ_COVERAGE_MANIFEST_OUT" } end
        return false
    end
    local errs = {}
    local root = io.popen("pwd -P"):read("*l")
    if os.getenv("NQ_EXPORT_EFFECTIVE_OUT") and os.getenv("NQ_EXPORT_EFFECTIVE_OUT") ~= "" then
        errs[#errs + 1] = "coverage: not allowed together with an effective export"
    end
    if os.getenv("NQ_VALIDATE_FIXTURE") and os.getenv("NQ_VALIDATE_FIXTURE") ~= "" then
        errs[#errs + 1] = "coverage: not allowed together with NQ_VALIDATE_FIXTURE"
    end
    if os.getenv("NQ_VALIDATE_SKIP_COMPILE") == "1" then
        errs[#errs + 1] = "coverage: needs the compiled database (unset NQ_VALIDATE_SKIP_COMPILE)"
    end
    if not tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or "") then
        errs[#errs + 1] = "coverage: NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set"
    end
    local Writer = dofile("tools/validation/SafeWrite.lua")
    -- The per-quest manifest must be private: inside the checkout only under
    -- private/ (SafeWrite also allows paths outside the checkout).
    local d, why = Writer.CheckDestination(man, root)
    if not d then errs[#errs + 1] = "coverage: manifest: " .. why end
    if agg and agg ~= "" then
        local d2, why2 = Writer.CheckDestination(agg, root)
        if not d2 then errs[#errs + 1] = "coverage: aggregate: " .. why2 end
        if agg == man then errs[#errs + 1] = "coverage: manifest and aggregate paths must differ" end
    end
    if #errs > 0 then return nil, errs end
    return { manifest = man, aggregate = (agg ~= "" and agg) or nil, root = root,
             force = os.getenv("NQ_EXPORT_FORCE") == "1" }
end

-- Runs after every M0 check passed. Returns true, summary or false, errors.
local function runCoverage(opts, QuestieDB, Q, levelCount)
    local Export = dofile("tools/validation/EffectiveExport.lua")
    local Coverage = dofile("tools/validation/Coverage.lua")
    local Prov = dofile("tools/validation/ExportProvenance.lua")
    local Writer = dofile("tools/validation/SafeWrite.lua")
    local ids = {}
    for id in pairs(QuestieDB.QuestPointers) do ids[#ids + 1] = id end
    local ctx, cerr = exportContext()
    if not ctx then return false, { cerr } end
    local results = Coverage.Run(Export, Q, ids, ctx)
    local agg = Coverage.Aggregate(results)
    local modules = {}
    for _, f in ipairs(loadedFiles) do
        if f:find("^Compat/NQuestie") then modules[#modules + 1] = f end
    end
    local tocInterface
    for l in io.lines("Questie-335.toc") do
        local v = l:match("^##%s*Interface:%s*(%d+)")
        if v then tocInterface = tonumber(v) end
    end
    local _, _, _, build = GetBuildInfo()
    local nq = rawget(_G, "NQuestieCustomQuestData")
    local prov, perr = Prov.Collect(opts.root, modules, {
        revision = type(nq) == "table" and nq.revision or nil,
        correctionCount = levelCount,
        expectedCorrectionCount = tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or ""),
        m0Checks = passes, tocInterface = tocInterface, buildInterface = build,
        harnessVersion = HARNESS_VERSION,
    })
    if not prov then return false, perr end
    local text = Coverage.FormatAggregate(agg, Export)
    io.write(text)
    local manifest = Export.Serialize(Coverage.Manifest(results, agg, prov),
        "N-Questie M2.2 COVERAGE MANIFEST (per quest). Not an export. Keep private.")
    local ok, where = Writer.WriteFile(opts.manifest, manifest, { repoRoot = opts.root, force = opts.force })
    if not ok then return false, { "coverage: manifest: " .. where } end
    if opts.aggregate then
        local ok2, w2 = Writer.WriteFile(opts.aggregate, text, { repoRoot = opts.root, force = opts.force })
        if not ok2 then return false, { "coverage: aggregate: " .. w2 } end
    end
    return true, where
end

-- Stage A1: opt-in read-only v2 round trip (NQ_V2_ROUNDTRIP=1). Checked
-- before M0; false when off, nil + errors when misconfigured. It never
-- writes: no output path exists, and the run is wrapped in NoWriteGuard.
local function roundTripOptions()
    local v = os.getenv("NQ_V2_ROUNDTRIP")
    if v == nil or v == "" then return false end
    local errs = {}
    if v ~= "1" then errs[#errs + 1] = "v2 round trip: NQ_V2_ROUNDTRIP must be 1" end
    for _, name in ipairs({ "NQ_EXPORT_EFFECTIVE_OUT", "NQ_EXPORT_QUESTS", "NQ_EXPORT_SELECTION", "NQ_EXPORT_FORCE",
        "NQ_COVERAGE_MANIFEST_OUT", "NQ_COVERAGE_AGGREGATE_OUT", "NQ_EXPORT_SCHEMA_VERSION", "NQ_EXPORT_V2_OUT",
        "NQ_V2_VERIFY_IN", "NQ_VALIDATE_FIXTURE" }) do
        local x = os.getenv(name)
        if x and x ~= "" then errs[#errs + 1] = "v2 round trip: not allowed together with " .. name .. " (read-only mode, one mode per run)" end
    end
    if os.getenv("NQ_VALIDATE_SKIP_COMPILE") == "1" then
        errs[#errs + 1] = "v2 round trip: needs the compiled database (unset NQ_VALIDATE_SKIP_COMPILE)"
    end
    if not tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or "") then
        errs[#errs + 1] = "v2 round trip: NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set"
    end
    if #errs > 0 then return nil, errs end
    return true
end

-- In-memory fingerprint of everything the round trip reads: every compiled
-- quest's exported keys (raw query values, not normalised), the quest ID
-- set, the killCreditObjectiveFirst set and the runtime overrides. Compared
-- as exact strings; never printed.
local function roundTripFingerprint(QuestieDB, Q, ids)
    local V2 = dofile("tools/validation/EffectiveExportV2.lua")
    local parts = {}
    for _, id in ipairs(ids) do
        parts[#parts + 1] = tostring(id)
        for _, k in ipairs(V2.KEYS) do parts[#parts + 1] = ser(Q(id, k)) end
    end
    local QC = QuestieLoader:ImportModule("QuestieCorrections")
    parts[#parts + 1] = ser(QC.killCreditObjectiveFirst)
    parts[#parts + 1] = ser(QuestieDB.questDataOverrides)
    local n = 0
    for _ in pairs(QuestieDB.QuestPointers) do n = n + 1 end
    parts[#parts + 1] = tostring(n)
    return table.concat(parts, "\1")
end

-- Runs after every M0 check passed. Returns true, summary or false, errors.
local function runRoundTrip(QuestieDB, Q)
    local RT = dofile("tools/validation/RoundTripV2.lua")
    local Guard = dofile("tools/validation/NoWriteGuard.lua")
    local ids = {}
    for id in pairs(QuestieDB.QuestPointers) do ids[#ids + 1] = id end
    table.sort(ids)
    local ctx, cerr = exportContext()
    if not ctx then return false, { cerr } end
    local before = roundTripFingerprint(QuestieDB, Q, ids)
    collectgarbage("collect")
    local mem0 = collectgarbage("count")
    local guard = Guard.Install()
    local okRun, r1, r2, t1, t2, peak = pcall(function()
        local c0 = os.clock()
        local _, a1 = RT.Run(Q, ids, ctx)
        local m1 = collectgarbage("count")
        local c1 = os.clock()
        local _, a2 = RT.Run(Q, ids, ctx) -- full second run, nothing reused
        local m2 = collectgarbage("count")
        return a1, a2, c1 - c0, os.clock() - c1, math.max(m1, m2)
    end)
    local blocked, kinds = Guard.Remove(guard)
    if not okRun then return false, { "v2 round trip: error: " .. tostring(r1) } end
    if blocked > 0 then
        local k = {}
        for name, c in pairs(kinds) do k[#k + 1] = name .. "=" .. c end
        table.sort(k)
        return false, { "v2 round trip: " .. blocked .. " write/process attempt(s) blocked: " .. table.concat(k, ",") }
    end
    local after = roundTripFingerprint(QuestieDB, Q, ids)
    local text1, text2 = RT.FormatAggregate(r1), RT.FormatAggregate(r2)
    io.write(text1)
    local unchanged, identical = before == after, text1 == text2
    io.write(string.format("%-44s %d\n", "compiled quest IDs", #ids))
    io.write(string.format("%-44s %s\n", "source data unchanged (fingerprint)", unchanged and "yes" or "NO"))
    io.write(string.format("%-44s %s\n", "repeat run aggregate identical", identical and "yes" or "NO"))
    io.write(string.format("%-44s %d\n", "write/process attempts blocked", blocked))
    io.write(string.format("%-44s %.2f / %.2f\n", "cpu seconds run 1 / run 2", t1, t2))
    io.write(string.format("%-44s %.1f\n", "lua heap growth peak (MiB, no GC forced)", (peak - mem0) / 1024))
    local errs = {}
    if r1.processed ~= #ids then errs[#errs + 1] = "v2 round trip: processed " .. r1.processed .. " of " .. #ids end
    if r1.buildErrors > 0 then errs[#errs + 1] = "v2 round trip: " .. r1.buildErrors .. " record(s) could not be built" end
    if r1.validateErrors > 0 then errs[#errs + 1] = "v2 round trip: " .. r1.validateErrors .. " record(s) failed v2 validation" end
    if r1.unclassified > 0 then errs[#errs + 1] = "v2 round trip: unclassified quests" end
    if r1.questsDiffering > 0 then errs[#errs + 1] = "v2 round trip: " .. r1.questsDiffering .. " quest(s) differ" end
    if r1.v1Differing > 0 then errs[#errs + 1] = "v2 round trip: " .. r1.v1Differing .. " SUPPORTED quest(s) differ from v1" end
    if r1.expectedM1Disagree > 0 then errs[#errs + 1] = "v2 round trip: m1 status disagrees with ExpectedM1" end
    if r1.supported + r1.unsupported ~= #ids then errs[#errs + 1] = "v2 round trip: status counts do not sum to the ID count" end
    if not unchanged then errs[#errs + 1] = "v2 round trip: compiled data changed during the run" end
    if not identical then errs[#errs + 1] = "v2 round trip: repeat run differs" end
    if #errs > 0 then return false, errs end
    return true
end

-- Stage A2: opt-in v2 export. Both NQ_EXPORT_SCHEMA_VERSION=2 and
-- NQ_EXPORT_V2_OUT=<absolute path> are required; either alone, any other
-- mode's variable, a relative or unsafe path, a destination inside the git
-- checkout (private/ included) or an existing destination is refused here,
-- before compile and M0. false when off, nil + errors when misconfigured.
local function v2ExportOptions()
    local sv, out = os.getenv("NQ_EXPORT_SCHEMA_VERSION"), os.getenv("NQ_EXPORT_V2_OUT")
    local hasSv, hasOut = sv ~= nil and sv ~= "", out ~= nil and out ~= ""
    if not hasSv and not hasOut then return false end
    local errs = {}
    if not hasSv then errs[#errs + 1] = "v2 export: NQ_EXPORT_V2_OUT given without NQ_EXPORT_SCHEMA_VERSION=2" end
    if not hasOut then errs[#errs + 1] = "v2 export: NQ_EXPORT_SCHEMA_VERSION given without NQ_EXPORT_V2_OUT" end
    if hasSv and sv ~= "2" then errs[#errs + 1] = "v2 export: NQ_EXPORT_SCHEMA_VERSION must be 2 (v1 uses its own variables)" end
    for _, name in ipairs({ "NQ_EXPORT_EFFECTIVE_OUT", "NQ_EXPORT_QUESTS", "NQ_EXPORT_SELECTION", "NQ_EXPORT_FORCE",
        "NQ_COVERAGE_MANIFEST_OUT", "NQ_COVERAGE_AGGREGATE_OUT", "NQ_V2_ROUNDTRIP", "NQ_V2_VERIFY_IN", "NQ_VALIDATE_FIXTURE" }) do
        local x = os.getenv(name)
        if x and x ~= "" then errs[#errs + 1] = "v2 export: not allowed together with " .. name .. " (one mode per run; v2 never replaces a file)" end
    end
    if os.getenv("NQ_VALIDATE_SKIP_COMPILE") == "1" then
        errs[#errs + 1] = "v2 export: needs the compiled database (unset NQ_VALIDATE_SKIP_COMPILE)"
    end
    if not tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or "") then
        errs[#errs + 1] = "v2 export: NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set so the correction count is asserted"
    end
    local root = io.popen("pwd -P"):read("*l")
    if hasOut then
        local Writer = dofile("tools/validation/SafeWrite.lua")
        local dest, why = Writer.CheckDestination(out, root)
        if not dest then
            errs[#errs + 1] = "v2 export: " .. why
        else
            local dirText = out:match("^(.*)/[^/]+$")
            if dirText == "" then dirText = "/" end
            if dest.dir ~= dirText then
                errs[#errs + 1] = "v2 export: the output directory path contains a symlink or is not canonical; give the real directory"
            end
            -- Lua 5.1 io.popen():close() does not reliably report the
            -- realpath subprocess exit status. A failed realpath may print a
            -- plausible absolute directory before exiting nonzero; never
            -- trust that stdout to judge whether the output is in the repo.
            local rcmd = "( realpath -e -- '" .. root:gsub("'", "'\\''") ..
                "' ) 2>/dev/null; nq_a2_root_rc=$?; printf '\\nNQ_A2_ROOT_EXIT:%s\\n' \"$nq_a2_root_rc\""
            local rok, rh = pcall(io.popen, rcmd)
            local rtext = (rok and rh) and (rh:read("*a") or "") or nil
            if rok and rh then rh:close() end
            local rdata, rstatus
            if type(rtext) == "string" then
                rdata, rstatus = rtext:match("^(.*)\nNQ_A2_ROOT_EXIT:(%d+)\n$")
            end
            local rroot = rstatus == "0" and rdata and rdata:match("^([^\n]*)\n?$") or nil
            if not rroot or rroot ~= root then
                errs[#errs + 1] = "v2 export: cannot verify the canonical checkout root; refusing output path"
            elseif dest.dir == rroot or dest.dir:sub(1, #rroot + 1) == rroot .. "/" then
                errs[#errs + 1] = "v2 export: the output directory is inside the git checkout (private/ included); use a private directory outside it"
            end
            local qf = "'" .. dest.final:gsub("'", "'\\''") .. "'"
            local exists = os.execute("test -e " .. qf .. " || test -L " .. qf)
            if exists == 0 or exists == true then
                errs[#errs + 1] = "v2 export: output file already exists or is a symlink; v2 never replaces a file"
            end
        end
    end
    if #errs > 0 then return nil, errs end
    return { out = out, root = root }
end

-- Runs after every M0 check passed. Returns true, info or false, errors.
local function runExportV2(opts, QuestieDB, Q, levelCount)
    local ExportV2 = dofile("tools/validation/ExportV2.lua")
    local Prov = dofile("tools/validation/ExportProvenance.lua")
    local ids = {}
    for id in pairs(QuestieDB.QuestPointers) do ids[#ids + 1] = id end
    table.sort(ids)
    local ctx, cerr = exportContext()
    if not ctx then return false, { cerr } end
    local before = roundTripFingerprint(QuestieDB, Q, ids)
    local modules = {}
    for _, f in ipairs(loadedFiles) do
        if f:find("^Compat/NQuestie") then modules[#modules + 1] = f end
    end
    local tocInterface
    for l in io.lines("Questie-335.toc") do
        local v = l:match("^##%s*Interface:%s*(%d+)")
        if v then tocInterface = tonumber(v) end
    end
    local _, _, _, build = GetBuildInfo()
    local nq = rawget(_G, "NQuestieCustomQuestData")
    local prov, perr = Prov.Collect(opts.root, modules, {
        revision = type(nq) == "table" and nq.revision or nil,
        correctionCount = levelCount,
        expectedCorrectionCount = tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or ""),
        m0Checks = passes, tocInterface = tocInterface, buildInterface = build,
        harnessVersion = HARNESS_VERSION,
    })
    if not prov then return false, perr end
    collectgarbage("collect")
    local mem0, c0 = collectgarbage("count"), os.clock()
    local ok, info = ExportV2.Export({
        query = Q, ids = ids, ctx = ctx, provenance = prov, out = opts.out, repoRoot = opts.root,
        expectCorrectionCount = levelCount, expectHarnessVersion = HARNESS_VERSION,
        preWrite = function()
            if roundTripFingerprint(QuestieDB, Q, ids) ~= before then return false, "compiled data changed during the export" end
            return true
        end,
    })
    if not ok then return false, info end
    local a = info.aggregate
    io.write(dofile("tools/validation/RoundTripV2.lua").FormatAggregate(a, "N-QUESTIE V2 EXPORT (checked on the parsed output text; counts only)"))
    io.write(string.format("%-44s %d\n", "compiled quest IDs", #ids))
    io.write(string.format("%-44s %d\n", "quests exported", a.processed))
    io.write(string.format("%-44s %d\n", "output bytes", info.bytes))
    io.write(string.format("%-44s %.2f\n", "cpu seconds (build, check, write)", os.clock() - c0))
    io.write(string.format("%-44s %.1f\n", "lua heap growth (MiB, no GC forced)", (collectgarbage("count") - mem0) / 1024))
    return true, info.final
end

-- Stage A2: opt-in READ-ONLY verification of a written v2 file
-- (NQ_V2_VERIFY_IN=<absolute path>). After M0 it parses and validates the
-- file and rebuilds every record against the freshly compiled database
-- (spec F1-F5 on the file itself). Never writes; the check runs under
-- NoWriteGuard. Refused with any other mode's variable.
local function v2VerifyOptions()
    local p = os.getenv("NQ_V2_VERIFY_IN")
    if p == nil or p == "" then return false end
    local errs = {}
    for _, name in ipairs({ "NQ_EXPORT_EFFECTIVE_OUT", "NQ_EXPORT_QUESTS", "NQ_EXPORT_SELECTION", "NQ_EXPORT_FORCE",
        "NQ_COVERAGE_MANIFEST_OUT", "NQ_COVERAGE_AGGREGATE_OUT", "NQ_V2_ROUNDTRIP", "NQ_EXPORT_SCHEMA_VERSION",
        "NQ_EXPORT_V2_OUT", "NQ_VALIDATE_FIXTURE" }) do
        local x = os.getenv(name)
        if x and x ~= "" then errs[#errs + 1] = "v2 verify: not allowed together with " .. name .. " (read-only mode, one mode per run)" end
    end
    if os.getenv("NQ_VALIDATE_SKIP_COMPILE") == "1" then errs[#errs + 1] = "v2 verify: needs the compiled database (unset NQ_VALIDATE_SKIP_COMPILE)" end
    if not tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or "") then errs[#errs + 1] = "v2 verify: NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set" end
    local root = io.popen("pwd -P"):read("*l")
    local Input = dofile("tools/validation/InputSchema.lua")
    local okp, resolved = Input.CheckInputPath(p, root)
    if not okp then errs[#errs + 1] = "v2 verify: " .. resolved end
    local state, serr = dofile("tools/validation/CheckoutState.lua").Check(root, dofile("tools/validation/ExportProvenance.lua"))
    if not state then
        for _, e in ipairs(serr) do errs[#errs + 1] = "v2 verify: " .. e end
    end
    if #errs > 0 then return nil, errs end
    local commit, tree = state.commit, state.tree
    return { path = resolved, root = root, commit = commit, tree = tree }
end

local function runVerifyV2(opts, QuestieDB, Q, levelCount)
    local ExportV2 = dofile("tools/validation/ExportV2.lua")
    local RT = dofile("tools/validation/RoundTripV2.lua")
    local Guard = dofile("tools/validation/NoWriteGuard.lua")
    local Input = dofile("tools/validation/InputSchema.lua")
    local f = io.open(opts.path, "rb")
    if not f then return false, { "v2 verify: cannot open input" } end
    local text = f:read(Input.MAX_BYTES + 1)
    f:close()
    local ids = {}
    for id in pairs(QuestieDB.QuestPointers) do ids[#ids + 1] = id end
    table.sort(ids)
    local ctx, cerr = exportContext()
    if not ctx then return false, { cerr } end
    local guard = Guard.Install()
    local okRun, doc, a, errs = pcall(function()
        local d, perr = ExportV2.ParseAndValidate(text, { expectCorrectionCount = levelCount })
        if not d then return nil, nil, perr end
        local agg, rerr = ExportV2.CheckParsed(d, Q, ids, ctx)
        return d, agg, rerr
    end)
    local blocked = Guard.Remove(guard)
    if not okRun then return false, { "v2 verify: error: " .. tostring(doc) } end
    if blocked > 0 then return false, { "v2 verify: " .. blocked .. " write/process attempt(s) blocked" } end
    if not doc then return false, errs end
    if not a then return false, errs end
    local p = doc.provenance
    local same = p.sourceCommit == opts.commit and p.sourceTree == opts.tree and p.sourceDirty == false
    io.write(RT.FormatAggregate(a, "N-QUESTIE V2 VERIFY (written file re-read and rebuilt; nothing written; counts only)"))
    io.write(string.format("%-44s %d\n", "compiled quest IDs", #ids))
    io.write(string.format("%-44s %d\n", "quests in file", #doc.quests))
    io.write(string.format("%-44s %s\n", "file provenance matches this checkout", same and "yes" or "NO"))
    io.write(string.format("%-44s %s\n", "file harnessVersion", tostring(p.harnessVersion)))
    io.write(string.format("%-44s %d\n", "write/process attempts blocked", blocked))
    if not same then return false, { "v2 verify: the file was not exported from this clean commit/tree" } end
    -- Re-check after the run: the checkout must still be clean and on the same commit.
    local after, aerr = dofile("tools/validation/CheckoutState.lua").Check(opts.root, dofile("tools/validation/ExportProvenance.lua"))
    if not after then
        local out = {}
        for _, e in ipairs(aerr) do out[#out + 1] = "v2 verify: " .. e end
        return false, out
    end
    if after.commit ~= opts.commit or after.tree ~= opts.tree then
        return false, { "v2 verify: checkout commit/tree changed during verification" }
    end
    return true
end

-- Runs after every M0 check passed. Returns true or false, errors.
local function runExport(opts, QuestieDB, Q, levelCount)
    local Export = dofile("tools/validation/EffectiveExport.lua")
    local Schema = dofile("tools/validation/EffectiveSchema.lua")
    local Prov = dofile("tools/validation/ExportProvenance.lua")
    local Writer = dofile("tools/validation/SafeWrite.lua")
    local exists = function(id) return QuestieDB.QuestPointers[id] ~= nil end
    local KEYS = { "requiredLevel", "questLevel", "objectives", "sourceItemId", "requiredSourceItems", "triggerEnd", "extraObjectives" }
    local function rawState()
        local t = {}
        for _, id in ipairs(opts.ids) do
            if exists(id) then for _, k in ipairs(KEYS) do t[#t + 1] = ser(normalize(Q(id, k))) end end
        end
        return table.concat(t, "\1")
    end
    local beforeState = rawState()
    local ctx, cerr = exportContext()
    if not ctx then return false, { cerr } end
    local records, errs = Export.Snapshot(Q, exists, opts.ids, ctx)
    if not records then return false, errs end
    if rawState() ~= beforeState then return false, { "export: compiled records changed during the snapshot" } end

    local modules = {}
    for _, f in ipairs(loadedFiles) do
        if f:find("^Compat/NQuestie") then modules[#modules + 1] = f end
    end
    local tocInterface
    for l in io.lines("Questie-335.toc") do
        local v = l:match("^##%s*Interface:%s*(%d+)")
        if v then tocInterface = tonumber(v) end
    end
    local _, _, _, build = GetBuildInfo()
    local nq = rawget(_G, "NQuestieCustomQuestData")
    local prov, perr = Prov.Collect(opts.root, modules, {
        revision = type(nq) == "table" and nq.revision or nil,
        correctionCount = levelCount,
        expectedCorrectionCount = tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or ""),
        m0Checks = passes, tocInterface = tocInterface, buildInterface = build,
        harnessVersion = HARNESS_VERSION,
    })
    if not prov then return false, perr end
    prov.questCount = #records
    local doc = Export.BuildDocument(records, prov)
    local ok, verr = Schema.Validate(doc, { expectKind = "effective", expectCorrectionCount = levelCount })
    if not ok then return false, verr end
    local text = Export.Serialize(doc, "N-Questie effective Questie records (nq-m2-effective v1). Generated by\n" ..
        "cli/validate-335.lua after all M0 checks passed. Public Questie data only.")
    local parsed = Schema.ParseString(text)
    if not parsed or not Schema.Validate(parsed) then return false, { "export: serialised output failed to re-parse" } end
    local wok, where = Writer.WriteFile(opts.out, text, { repoRoot = opts.root, force = opts.force })
    if not wok then return false, { "export: " .. where } end
    local back, berr = Schema.LoadFile(where, opts.root, { expectKind = "effective", expectCorrectionCount = levelCount })
    if not back then return false, berr end
    return true, where
end

local function run()
    local rtOpts, rtErr = roundTripOptions()
    if rtOpts == nil then
        for _, e in ipairs(rtErr) do print("\27[31m" .. e .. "\27[0m") end
        print("\27[31m[validate-335] v2 round trip refused before validation; nothing run\27[0m")
        os.exit(1)
    end
    local v2Opts, v2Err = v2ExportOptions()
    if v2Opts == nil then
        for _, e in ipairs(v2Err) do print("\27[31m" .. e .. "\27[0m") end
        print("\27[31m[validate-335] v2 export refused before validation; nothing written\27[0m")
        os.exit(1)
    end
    local verifyOpts, verifyErr = v2VerifyOptions()
    if verifyOpts == nil then
        for _, e in ipairs(verifyErr) do print("\27[31m" .. e .. "\27[0m") end
        print("\27[31m[validate-335] v2 verify refused before validation; nothing run\27[0m")
        os.exit(1)
    end
    local exportOpts, exportErr = exportOptions()
    if exportOpts == nil then
        for _, e in ipairs(exportErr) do print("\27[31m" .. e .. "\27[0m") end
        print("\27[31m[validate-335] export refused before validation; nothing written\27[0m")
        os.exit(1)
    end
    local coverageOpts, coverageErr = coverageOptions()
    if coverageOpts == nil then
        for _, e in ipairs(coverageErr) do print("\27[31m" .. e .. "\27[0m") end
        print("\27[31m[validate-335] coverage refused before validation; nothing written\27[0m")
        os.exit(1)
    end
    print("\27[36m[validate-335] Loading Questie-335.toc as a 3.3.5a client\27[0m")
    loadTOC("Questie-335.toc")

    -- Files that cannot load headless (UI frames) are expected; anything in
    -- Database/, Compat/ or the core loader failing is a hard error.
    for file, err in pairs(loadErrors) do
        local critical = file:find("^Database/") or file:find("^Compat/") or
                         file == "Modules/QuestieInit.lua" or file == "Modules/QuestieCompat.lua"
        if critical then check(false, "load error in " .. file .. ": " .. err)
        else print("note: headless load skipped " .. file .. " (" .. err:sub(1, 80) .. ")") end
    end

    check(QuestieCompat.Is335 == true, "QuestieCompat.Is335 must be true (build 30300)")
    check(Questie.IsWotlk == true, "Questie.IsWotlk must be true for Questie-335.toc")
    check(nqCallbacks >= 6, "expected at least 6 N-Questie correction registrations (2001, 1203, 8+11+9 levels), got " .. nqCallbacks)

    Questie.Debug = function() end
    Questie.Error = function(_, text) io.stderr:write(tostring(text) .. "\n") end
    Questie.Warning = Questie.Error
    Questie.db = { char = { showEventQuests = false }, global = {}, profile = {} }
    QuestieConfig = {}

    local QuestieDB = QuestieLoader:ImportModule("QuestieDB")
    local QuestieCorrections = QuestieLoader:ImportModule("QuestieCorrections")

    QuestieDB.npcData = loadstring(QuestieDB.npcData)()
    QuestieDB.objectData = loadstring(QuestieDB.objectData)()
    QuestieDB.questData = loadstring(QuestieDB.questData)()
    QuestieDB.itemData = loadstring(QuestieDB.itemData)()

    for name, key in pairs(QK) do
        check(QuestieDB.questKeys[name] == key, "questKeys." .. name .. " expected " .. key)
    end

    local fixture = os.getenv("NQ_VALIDATE_FIXTURE")
    local restoredFixture
    if RESTORED_CANDIDATE then
        restoredFixture=assert(loadfile(fixture))()
    elseif fixture and fixture ~= "" and not PLR_FIXTURE then
        print("\27[33m[validate-335] Applying synthetic fixture " .. fixture .. "\27[0m")
        local ctx = { QuestieDB = QuestieDB, QK = QK }
        -- Register a callback that the harness treats as an N-Questie file.
        ctx.registerNQuestie = function(dbName, callback)
            currentFile = "Compat/NQuestieSyntheticFixture.lua"
            QuestieCompat.RegisterCorrection(dbName, callback)
            currentFile = nil
        end
        assert(loadfile(fixture))(ctx)
    end

    Questie:SetIcons()
    QuestieLoader:ImportModule("ZoneDB"):Initialize()

    -- Take the "after" snapshot as soon as QuestieCompat.LoadCorrections returns,
    -- before the inherited faction inference that follows it in Initialize().
    local loadCorrections = QuestieCompat.LoadCorrections
    QuestieCompat.LoadCorrections = function(...)
        loadCorrections(...)
        if restoredFixture then
            -- Apply only after the complete normal correction pipeline.
            -- Reuse the production field application function, not direct writes.
            local apply,validationTables=...
            restoredFixture(QuestieDB,QK,apply,validationTables)
        end
        for dbName in pairs(snapshots.before) do
            snapshots.after[dbName] = snapshot(QuestieDB[dbName])
        end

    end

    local t0 = os.clock()
    QuestieCorrections:Initialize()
    print(string.format("[validate-335] Corrections applied in %.1fs", os.clock() - t0))

    ---------------------------------------------------------------------------
    -- Unrelated-data preservation
    ---------------------------------------------------------------------------
    check(snapshots.before.questData ~= nil, "N-Questie questData corrections never ran")
    for _, dbName in ipairs({ "questData", "npcData", "objectData", "itemData" }) do
        local before, after = snapshots.before[dbName], snapshots.after[dbName]
        if before and after then
            local allowed, unexpected = ALLOWED[dbName], 0
            local seen = {}
            for id, afterFields in pairs(after) do
                seen[id] = true
                local beforeFields = before[id]
                local rule = allowed[id]
                if not beforeFields then
                    if rule ~= "*" then
                        unexpected = unexpected + 1
                        check(false, dbName .. " " .. tostring(id) .. ": new record not allow-listed")
                    end
                elseif rule ~= "*" then
                    local fields = {}
                    for f in pairs(afterFields) do fields[f] = true end
                    for f in pairs(beforeFields) do fields[f] = true end
                    for f in pairs(fields) do
                        if beforeFields[f] ~= afterFields[f] and not (rule and rule[f]) then
                            unexpected = unexpected + 1
                            check(false, dbName .. " " .. tostring(id) .. " field " .. tostring(f) .. " changed but is not allow-listed")
                        end
                    end
                end
            end
            for id in pairs(before) do
                if not seen[id] then
                    unexpected = unexpected + 1
                    check(false, dbName .. " " .. tostring(id) .. ": record removed")
                end
            end
            local hb, n = digest(before)
            local ha = digest(after)
            print(string.format("[validate-335] %-10s records=%d before=%s after=%s unexpected=%d", dbName, n, hb, ha, unexpected))
            if dbName == "questData" then
                -- Informational (not an extra check): exact quest ID changes made by
                -- the N-Questie callbacks. Inherited Questie corrections that run
                -- earlier are part of the "before" set.
                local added, removed = {}, {}
                for id in pairs(after) do if not before[id] then added[#added + 1] = tostring(id) end end
                for id in pairs(before) do if not after[id] then removed[#removed + 1] = tostring(id) end end
                table.sort(added); table.sort(removed)
                print(string.format("[validate-335] questData IDs added by N-Questie: %s; removed: %s",
                    #added > 0 and table.concat(added, ",") or "none", #removed > 0 and table.concat(removed, ",") or "none"))
            end
            check(unexpected == 0, dbName .. ": " .. unexpected .. " unexpected change(s)")
        end
    end

    ---------------------------------------------------------------------------
    -- Quest 2001 (custom quest, PR #2)
    ---------------------------------------------------------------------------
    local before = snapshots.before.questData or {}
    local q = QuestieDB.questData[2001]
    check(before[2001] == nil, "quest 2001 must not exist in the base DB (overlay adds it)")
    check(type(q) == "table", "quest 2001 missing after corrections")
    if type(q) == "table" then
        check(q[QK.name] == "Ravenclaw Cleanup", "2001 name")
        check(q[QK.requiredLevel] == 12 and q[QK.questLevel] == 16, "2001 levels 12/16")
        check(q[QK.zoneOrSort] == 130, "2001 zoneOrSort 130")
        check(q[QK.requiredRaces] == 690, "2001 requiredRaces 690")
        check(q[QK.questFlags] == 8, "2001 questFlags 8")
        check(ser(q[QK.startedBy]) == ser({ { 2121 } }), "2001 startedBy {{2121}}")
        check(ser(q[QK.finishedBy]) == ser({ { 2121 } }), "2001 finishedBy {{2121}}")
        check(ser(q[QK.preQuestSingle]) == ser({ 437 }), "2001 preQuestSingle {437}")
        check(ser(q[QK.objectives]) == ser({ { { 1868 }, { 1869 } } }), "2001 kill objectives 1868/1869")
    end
    local npc = QuestieDB.npcData[2121]
    if type(npc) == "table" then
        local function has(list, v) for _, x in ipairs(list or {}) do if x == v then return true end end return false end
        check(has(npc[10], 2001) and has(npc[11], 2001), "NPC 2121 questStarts/questEnds include 2001")
    else
        check(false, "NPC 2121 missing")
    end

    ---------------------------------------------------------------------------
    -- Quest 1203 (PR #6)
    ---------------------------------------------------------------------------
    local b1203, q1203 = before[1203], QuestieDB.questData[1203]
    check(type(q1203) == "table" and b1203 ~= nil, "quest 1203 present before and after")
    if type(q1203) == "table" and b1203 then
        local obj = q1203[QK.objectives]
        check(type(obj) == "table" and type(obj[3]) == "table" and #obj[3] == 1 and
              type(obj[3][1]) == "table" and obj[3][1][1] == 3853, "1203 item objective is 3853")
        check(type(q1203[QK.objectivesText]) == "table" and
              tostring(q1203[QK.objectivesText][1]):find("Moonsteel Broadsword", 1, true) ~= nil,
              "1203 objective text mentions Moonsteel Broadsword")
        check(q1203[QK.requiredLevel] == 30 and q1203[QK.questLevel] == 35, "1203 levels stay 30/35")
        check(ser(q1203[QK.startedBy]) == ser({ { 4792 } }), "1203 startedBy {{4792}} unchanged")
        check(ser(q1203[QK.preQuestSingle]) == ser({ 1206 }), "1203 preQuestSingle {1206} unchanged")
        check(ser(q1203[QK.exclusiveTo]) == (b1203[QK.exclusiveTo] or "nil"), "1203 exclusiveTo unchanged")
        local orig = snapshots.orig1203Objectives
        check(type(orig) == "table" and ser(orig) == snapshots.orig1203ObjectivesSer,
              "1203 original objectives table was not mutated")
        if type(orig) == "table" and type(obj) == "table" then
            for slot = 1, 6 do
                if slot ~= 3 then
                    check(ser(obj[slot]) == ser(orig[slot]), "1203 objective slot " .. slot .. " intact")
                end
            end
        end
    end

    ---------------------------------------------------------------------------
    -- M1 objective rules on the real effective records for quest 1203.
    -- The server-shaped row is synthetic, built from the public facts in
    -- docs/REVIEW-2026-10-14.md (one Moonsteel Broadsword, item 3853).
    ---------------------------------------------------------------------------
    do
        local Rules = dofile("tools/validation/ObjectiveRules.lua")
        local row = Rules.FromQuestTemplateRow({ ID = 1203, RequiredItemId1 = 3853, RequiredItemCount1 = 1 })
        local stock = { [QK.objectives] = snapshots.orig1203Objectives }
        local stockClass = Rules.Worst(Rules.Compare(row, stock))
        local effectiveClass = Rules.Worst(Rules.Compare(row, QuestieDB.questData[1203]))
        print("[validate-335] M1 rules on quest 1203: stock Questie = " .. stockClass .. ", effective N-Questie = " .. effectiveClass)
        check(stockClass == "CONFIRMED_MISMATCH", "M1: stock Questie 1203 must classify as CONFIRMED_MISMATCH (got " .. stockClass .. ")")
        check(effectiveClass == "EXPECTED_REPRESENTATION_DIFF",
              "M1: corrected 1203 must classify as EXPECTED_REPRESENTATION_DIFF only (got " .. effectiveClass .. ")")
    end

    ---------------------------------------------------------------------------
    -- Reviewed level corrections (PR #7 Dustwallow, #8 early zones,
    -- PR #13 Classic chain quests),
    -- each with its own expected values. Unchanged fields must stay equal.
    ---------------------------------------------------------------------------
    local levelCount = 0
    for id, v in pairs(LEVEL_CORRECTIONS) do
        levelCount = levelCount + 1
        local tag = v[5] .. " quest " .. id
        local bq, aq = before[id], QuestieDB.questData[id]
        check(bq ~= nil and type(aq) == "table", tag .. " present")
        if bq and type(aq) == "table" then
            check(bq[QK.requiredLevel] == ser(v[1]) and bq[QK.questLevel] == ser(v[2]),
                  tag .. " original levels " .. v[1] .. "/" .. v[2] .. " (got " ..
                  tostring(bq[QK.requiredLevel]) .. "/" .. tostring(bq[QK.questLevel]) .. ")")
            check(aq[QK.requiredLevel] == v[3], tag .. " requiredLevel " .. v[3] .. " (got " .. tostring(aq[QK.requiredLevel]) .. ")")
            check(aq[QK.questLevel] == v[4], tag .. " questLevel " .. v[4] .. " (got " .. tostring(aq[QK.questLevel]) .. ")")
            if v[1] == v[3] then
                check(ser(aq[QK.requiredLevel]) == bq[QK.requiredLevel], tag .. " requiredLevel must stay unchanged")
            end
            if v[2] == v[4] then
                check(ser(aq[QK.questLevel]) == bq[QK.questLevel], tag .. " questLevel must stay unchanged")
            end
        end
    end
    local raidCount = 0
    for id, name in pairs(RAID_PREREQUISITES) do
        raidCount = raidCount + 1
        local bq, aq = before[id], QuestieDB.questData[id]
        check(bq and aq and aq[QK.name] == name, "raid prerequisite identity "..id)
        if bq and aq then
            check((bq[QK.preQuestSingle] == nil or bq[QK.preQuestSingle] == ser({}))
                and (bq[QK.preQuestGroup] == nil or bq[QK.preQuestGroup] == ser({})), "raid original prerequisite absent "..id)
            check(ser(aq[QK.preQuestSingle]) == ser({9233}), "raid exact prerequisite "..id)
        end
    end
    local onyxiaCount=0
    for db,rows in pairs(ONYXIA_RELATIONSHIPS) do
        for id,spec in pairs(rows) do
            local bq,aq=snapshots.before[db][id],QuestieDB[db][id]
            check(bq and aq and aq[1]==spec.name,"Onyxia identity "..db.." "..id)
            if bq and aq then
                for k,f in pairs(spec.fields) do
                    onyxiaCount=onyxiaCount+1
                    local prior=bq[k]
                    check(prior==ser(f.old) or (f.old==nil and (prior==nil or prior==ser({}) or (db=="itemData" and prior=="0"))),"Onyxia old field "..db.." "..id.."/"..k)
                    check(ser(aq[k])==ser(f.new),"Onyxia new field "..db.." "..id.."/"..k)
                end
            end
        end
    end
    check(next(ONYXIA_RELATIONSHIPS)==nil or onyxiaCount==27,"Onyxia exact scope")
    if BOLVAR_MARKER then
        local old,new=snapshots.before.npcData[1748],QuestieDB.npcData[1748]
        check(old and new and new[1]=="Highlord Bolvar Fordragon","Bolvar identity")
        check(old and (old[7]==nil or old[7]==ser({})) and old[9]=="0","Bolvar original map fields")
        check(new and ser(new[7])==ser({[1519]={{80.18,38.78}}}) and new[9]==1519,"Bolvar exact map fields")
        print("[validate-335] Bolvar marker fields asserted: 2")
    end
    if RESTORED_RELATIONSHIPS then
        for id,npc in pairs({[7181]=13840,[7202]=13841,[9681]=17717}) do
            local row=QuestieDB.questData[id]
            check(row and ser(row[QK.startedBy])==ser({{npc}}),"restored exact starter "..id)
            if id~=9681 then check(row and row[QK.specialFlags]==0,"restored nonrepeatable "..id) end
        end
        for id,npc in pairs({[7181]=13840,[7202]=13841,[9681]=17718}) do
            local row=QuestieDB.npcData[npc]
            local found=false
            for _,v in ipairs(row and row[10] or {}) do if v==id then found=true end end
            check(found==(id~=9681),"restored reverse relation "..id)
        end
    end
    if RESTORED_ACTIVE or RESTORED_CANDIDATE then
        local a,b=QuestieDB.questData[109681],QuestieDB.questData[109684]
        check(not snapshots.before.questData[109681] and not snapshots.before.questData[109684],"restored candidate IDs absent before test")
        check(a and b,"both restored rows admitted in full DB")
        check(a and a[QK.name]=="A Study in Power" and a[QK.questLevel]==-1 and a[QK.requiredLevel]==12,"restored first identity and level")
        check(b and b[QK.name]=="Claiming the Light" and b[QK.questLevel]==-1 and b[QK.requiredLevel]==12,"restored second identity and level")
        check(a and not a[QK.objectives],"no invented direct objective")
        check(b and b[11]==24157 and b[QK.objectives][3][1][1]==24156,"provided item and collected item differ")
        check(ser(QuestieDB.questData[9685][QK.preQuestSingle])==ser({9684,63866,109684}),"alternate predecessor preserved")
    end
    if PLR_FIXTURE then
        check(QuestieCompat.NQuestiePlainsrunningConfigured==true,"Plainsrunning TOC data activation")
        local manifest=QuestieLoader:ImportModule("NQuestiePlainsrunning").Manifest
        for _,id in ipairs(PLR_IDS) do
            check(not before[id],"Plainsrunning quest ID absent before correction "..id)
            local row=QuestieDB.questData[id]
            check(row and row[QK.name]==manifest.quests[id].name,"Plainsrunning quest admitted "..id)
        end
        check(not snapshots.before.npcData[91000] and QuestieDB.npcData[91000]~=nil,"new Elder source admitted")
        for _,id in ipairs({91000,91001,91002}) do
            check(not snapshots.before.itemData[id] and QuestieDB.itemData[id]~=nil,"new quest item admitted "..id)
        end
        for id=91001,91009 do
            check(ser(snapshots.before.npcData[id])==ser(snapshots.after.npcData[id]),"no virtual/summon NPC mutation "..id)
        end
        check(ser(snapshots.before.itemData[91003])==ser(snapshots.after.itemData[91003]),"junk item remains unchanged")
    end
    print("[validate-335] Onyxia relationship fields asserted: "..onyxiaCount)
    print("[validate-335] raid prerequisites asserted: "..raidCount)
    print("[validate-335] level corrections asserted: " .. levelCount)
    local expectedCount = tonumber(os.getenv("NQ_VALIDATE_EXPECT_LEVEL_COUNT") or "")
    if expectedCount then
        check(levelCount == expectedCount, "expected " .. expectedCount .. " level corrections, found " .. levelCount)
    end

    ---------------------------------------------------------------------------
    -- Compile through the real DB compiler and read back compiled values
    ---------------------------------------------------------------------------
    if os.getenv("NQ_VALIDATE_SKIP_COMPILE") ~= "1" and #failures == 0 then
        -- Baseline for the compiled round trip: the source table exactly as
        -- handed to the compiler (after the full Initialize() pipeline,
        -- including inherited post-correction steps such as faction inference).
        local norm = {}
        for id, record in pairs(QuestieDB.questData) do
            local fields = {}
            for _, key in ipairs(COMPILED_KEYS) do
                fields[key] = ser(normalize(record[QuestieDB.questKeys[key]]))
            end
            norm[id] = fields
        end
        snapshots.afterNormalized = norm
        local QuestieDBCompiler = QuestieLoader:ImportModule("DBCompiler")
        t0 = os.clock()
        QuestieDBCompiler:Compile(function() end)
        -- Exercise the exact 3.3.5a startup guard against all compiled public
        -- tables, not a second implementation or only small synthetic rows.
        local inspect = QuestieLoader:ImportModule("QuestieInit").private.InspectCompiledCache
        local cache = Questie.db.global
        local cacheTime = os.clock()
        local valid, sizes = inspect(cache)
        check(valid, "full compiled cache passes startup structural guard: " .. tostring(sizes))
        if valid then
            local warm = inspect(cache, sizes)
            check(warm, "full compiled cache passes saved-length preflight")
            local total = 0
            for _, key in ipairs({"npc", "obj", "quest", "item"}) do
                local ptrs = cache[key.."Ptrs"]
                local hi, lo = string.byte(ptrs, 1, 2)
                local count = hi*256 + lo
                total = total + count
                print(string.format("[validate-335] cache %s: %d pointers, %d binary bytes", key, count, #cache[key.."Bin"]))
            end
            print(string.format("[validate-335] full cache structural preflight: %d pointers, two scans %.3fs (headless CPU only)", total, os.clock()-cacheTime))
            -- Same-length damage in a real pointer map: copy the eight
            -- immutable strings, never alter the original global cache.
            local damaged = {}
            for _, key in ipairs({"npc", "obj", "quest", "item"}) do
                damaged[key.."Bin"], damaged[key.."Ptrs"] = cache[key.."Bin"], cache[key.."Ptrs"]
            end
            local ptrs = damaged.questPtrs
            damaged.questPtrs = ptrs:sub(1,5)..string.char(0,0,0)..ptrs:sub(9)
            local goodZero, whyZero = inspect(damaged, sizes)
            check(not goodZero and tostring(whyZero):find("invalid or duplicate pointer",1,true) ~= nil,
                "full cache rejects same-length zero pointer")
            damaged.questPtrs = ptrs:sub(1,5)..ptrs:sub(12,14)..ptrs:sub(9)
            local goodDuplicate, whyDuplicate = inspect(damaged, sizes)
            check(not goodDuplicate and tostring(whyDuplicate):find("invalid or duplicate pointer",1,true) ~= nil,
                "full cache rejects same-length duplicate offset")
            damaged.questPtrs = ptrs:sub(1,2)..ptrs:sub(9,11)..ptrs:sub(6)
            local goodId, whyId = inspect(damaged, sizes)
            check(not goodId and tostring(whyId):find("invalid or duplicate pointer",1,true) ~= nil,
                "full cache rejects same-length duplicate id")
            damaged.questPtrs = ptrs
            damaged.itemBin = damaged.itemBin:sub(1,-2)
            local goodTruncation, whyTruncation = inspect(damaged, sizes)
            check(not goodTruncation and tostring(whyTruncation):find("cache length changed",1,true) ~= nil,
                "full cache rejects truncated item binary")
            check(inspect(cache, sizes), "full original cache remains valid after isolated faults")
        end
        QuestieDB:Initialize()
        print(string.format("[validate-335] Compiled in %.1fs", os.clock() - t0))
        local Q = QuestieDB.QueryQuestSingle
        check(Q(1203, "questLevel") == 35 and Q(1203, "requiredLevel") == 30, "compiled 1203 levels 30/35")
        local cobj = Q(1203, "objectives")
        check(type(cobj) == "table" and cobj[3] and cobj[3][1] and cobj[3][1][1] == 3853, "compiled 1203 item 3853")
        check(Q(2001, "name") == "Ravenclaw Cleanup", "compiled 2001 name")
        for id, v in pairs(LEVEL_CORRECTIONS) do
            check(Q(id, "requiredLevel") == v[3] and Q(id, "questLevel") == v[4],
                  "compiled " .. id .. " levels " .. v[3] .. "/" .. v[4])
        end
        -- Headless harness does not run the character login completion cache.
        -- Supply isolated completion state only for this prerequisite test.
        local previousComplete = Questie.db.char.complete
        local complete = {}
        Questie.db.char.complete = complete
        local hidden = QuestieCorrections.hiddenQuests
        for id in pairs(RAID_PREREQUISITES) do
            local prereq = Q(id,"preQuestSingle")
            check(ser(prereq) == ser({9233}), "compiled raid prerequisite "..id)
            complete[9233] = nil
            check(not QuestieDB:IsPreQuestSingleFulfilled(prereq), "missing Handbook blocks prerequisite "..id)
            check(hidden[id] == true and not QuestieDB.IsDoable(id), "raid stays hidden before Handbook "..id)
            complete[9233] = true
            check(QuestieDB:IsPreQuestSingleFulfilled(prereq), "completed Handbook satisfies prerequisite "..id)
            check(hidden[id] == true and not QuestieDB.IsDoable(id), "raid stays hidden after Handbook "..id)
        end
        Questie.db.char.complete = previousComplete
        local query={questData=Q,npcData=QuestieDB.QueryNPCSingle,itemData=QuestieDB.QueryItemSingle}
        local keys={questData=QuestieDB.questKeysReversed,npcData=QuestieDB.npcKeysReversed,itemData=QuestieDB.itemKeysReversed}
        for db,rows in pairs(ONYXIA_RELATIONSHIPS) do
            for id,spec in pairs(rows) do
                for k,f in pairs(spec.fields) do
                    check(ser(normalize(query[db](id,keys[db][k])))==ser(normalize(f.new)),"compiled Onyxia "..db.." "..id.."/"..k)
                end
                if db=="questData" then
                    check(hidden[id] and not QuestieDB.IsDoable(id),"Onyxia stays hidden "..id)
                end
            end
        end
        if BOLVAR_MARKER then
            local npc=QuestieDB.QueryNPCSingle
            local spawns=npc(1748,"spawns")
            local points=spawns and spawns[1519]
            local p=points and points[1]
            check(npc(1748,"zoneID")==1519,"compiled Bolvar zone")
            check(spawns and next(spawns,1519)==nil and #points==1 and p and
                math.abs(p[1]-80.18)<0.011 and math.abs(p[2]-38.78)<0.011,"compiled Bolvar exact marker within codec precision")
        end
        if RESTORED_RELATIONSHIPS then
            for id,npc in pairs({[7181]=13840,[7202]=13841,[9681]=17717}) do
                check(ser(normalize(Q(id,"startedBy")))==ser({{npc}}),"compiled restored starter "..id)
                if id~=9681 then check(Q(id,"specialFlags")==0 or Q(id,"specialFlags")==nil,"compiled nonrepeatable "..id) end
            end
            for id,npc in pairs({[7181]=13840,[7202]=13841,[9681]=17718}) do
                local found=false
                for _,v in ipairs(QuestieDB.QueryNPCSingle(npc,"questStarts") or {}) do if v==id then found=true end end
                check(found==(id~=9681),"compiled restored reverse relation "..id)
            end
            check(hidden[7381] and hidden[7382],"Korrak blacklist preserved")
        end
        if RESTORED_ACTIVE or RESTORED_CANDIDATE then
            for id,start in pairs({[109681]=17717,[109684]=17718}) do
                local finish=start==17717 and 17718 or 17717
                check(Q(id,"requiredLevel")==12 and Q(id,"questLevel")==-1,"compiled scaled level "..id)
                check(Q(id,"requiredRaces")==512 and Q(id,"requiredClasses")==2,"compiled class and race "..id)
                check(ser(normalize(Q(id,"startedBy")))==ser({{start}}),"compiled restored starter "..id)
                check(ser(normalize(Q(id,"finishedBy")))==ser({{finish}}),"compiled restored ender "..id)
                check(Q(id,"specialFlags")==0 or Q(id,"specialFlags")==nil,"compiled restored nonrepeatable "..id)
                check(not hidden[id],"restored candidate not inherited hidden "..id)
                local function has(list,want)
                    for _,v in ipairs(list or {}) do if v==want then return true end end
                    return false
                end
                check(has(QuestieDB.QueryNPCSingle(start,"questStarts"),id),"compiled restored reverse starter "..id)
                check(has(QuestieDB.QueryNPCSingle(finish,"questEnds"),id),"compiled restored reverse ender "..id)
            end
            check(Q(109684,"sourceItemId")==24157,"compiled provided item")
            local obj=Q(109684,"objectives")
            check(obj and obj[3] and #obj[3]==1 and obj[3][1][1]==24156,"compiled item objective")
            check(not normalize(Q(109681,"objectives")),"compiled no direct objectives")
            check(ser(Q(109681,"preQuestSingle"))==ser({9678}),"compiled first prerequisite")
            check(ser(Q(109684,"preQuestSingle"))==ser({109681}),"compiled second prerequisite")
            local alt=Q(9685,"preQuestSingle")
            check(ser(alt)==ser({9684,63866,109684}),"compiled all successor alternatives")
            local oldComplete=Questie.db.char.complete
            for _,id in ipairs(alt or {}) do
                Questie.db.char.complete={[id]=true}
                check(QuestieDB:IsPreQuestSingleFulfilled(alt),"alternate completion satisfies "..id)
            end
            Questie.db.char.complete={}
            check(not QuestieDB:IsPreQuestSingleFulfilled(alt),"no predecessor blocks")
            Questie.db.char.complete=oldComplete
            print(RESTORED_ACTIVE and "RESTORED_FULL_DB_ACTIVE_PASS" or "RESTORED_FULL_DB_CANDIDATE_PASS")
        end
        if PLR_FIXTURE then
            local module=QuestieLoader:ImportModule("NQuestiePlainsrunning")
            local records=module.ProjectQuests(module.Manifest)
            local function has(list,id)
                for _,v in ipairs(list or {}) do if v==id then return true end end
                return false
            end
            local function objectiveIds(list)
                local ids={}
                for i,v in ipairs(list or {}) do ids[i]=v[1] end
                return ids
            end
            for _,id in ipairs(PLR_IDS) do
                local record=records[id]
                for _,field in ipairs({"name","requiredLevel","questLevel","zoneOrSort","requiredRaces","requiredClasses","questFlags","specialFlags","nextQuestInChain"}) do
                    local expected=record[field]
                    if expected~=nil then
                        local actual=Q(id,field)
                        check(actual==expected or (expected==0 and actual==nil),"Plainsrunning compiled "..field.." "..id)
                    end
                end
                for _,pair in ipairs({{"startedBy","startedByNpcs","questStarts"},{"finishedBy","finishedByNpcs","questEnds"}}) do
                    local source=Q(id,pair[1])
                    check(source and ser(source[1])==ser(record[pair[2]]),"Plainsrunning compiled "..pair[1].." "..id)
                    for _,npc in ipairs(record[pair[2]]) do
                        check(has(QuestieDB.QueryNPCSingle(npc,pair[3]),id),"Plainsrunning compiled reverse "..pair[3].." "..npc.."/"..id)
                    end
                end
                for _,key in ipairs({"preQuestSingle","preQuestGroup"}) do
                    check(ser(normalize(Q(id,key)))==ser(normalize(record[key])),"Plainsrunning compiled "..key.." "..id)
                end
                local objectives=Q(id,"objectives") or {}
                check(ser(objectiveIds(objectives[1]))==ser(record.killNpcs or {}),"Plainsrunning ordinary kill objectives "..id)
                check(ser(objectiveIds(objectives[3]))==ser(record.itemObjectives or {}),"Plainsrunning item objectives "..id)
                check(#(objectives[5] or {})==#(record.scriptedCredits or {}),"Plainsrunning credit count "..id)
                for index,pair in ipairs(record.scriptedCredits or {}) do
                    local credit=objectives[5] and objectives[5][index]
                    check(credit and credit[2]==pair[1] and ser(credit[1])==ser({pair[2]}),"Plainsrunning scripted root and real NPC "..id.."/"..index)
                end
            end
            local npc=QuestieDB.QueryNPCSingle
            local spawn=(npc(91000,"spawns") or {})[215]
            check(npc(91000,"name")=="Elder Stonehoof" and npc(91000,"zoneID")==215,"compiled Elder identity and zone")
            check(spawn and #spawn==1 and math.abs(spawn[1][1]-50)<0.03 and math.abs(spawn[1][2]-50)<0.03,"disposable Elder marker preserved at codec precision")
            local sources=module.ProjectSources(QuestieCompat.NQuestiePlainsrunningLocalPoint)
            for id,row in pairs(sources.items) do
                check(QuestieDB.QueryItemSingle(id,"name")==row.name,"compiled Plainsrunning item name "..id)
                check(ser(QuestieDB.QueryItemSingle(id,"npcDrops"))==ser(row.npcDrops),"compiled Plainsrunning item drops "..id)
            end
            if #failures==0 then print("NQ_PLAINSRUNNING_FULL_DB_PASS quests=10") end
        end
        -- Compiled round trip for every quest: levels and prerequisite /
        -- chain fields must equal the post-correction source table.
        -- Runtime overrides (QuestieDB.questDataOverrides) are applied on top of
        -- the compiled data by the query handle. None may shadow an N-Questie
        -- correction; set them aside to compare the compiled binary itself.
        local overrides, saved, overrideCount = QuestieDB.questDataOverrides, {}, 0
        for id, v in pairs(overrides) do
            saved[id] = v; overrideCount = overrideCount + 1
            check(not LEVEL_CORRECTIONS[id] and not RAID_PREREQUISITES[id] and not (ONYXIA_RELATIONSHIPS.questData and ONYXIA_RELATIONSHIPS.questData[id]) and id ~= 1203 and id ~= 2001 and not (PLR_FIXTURE and ALLOWED.questData[id]=="*" and id>=91000 and id<=91100),
                  "runtime questDataOverrides shadows N-Questie corrected quest " .. tostring(id))
        end
        for id in pairs(saved) do overrides[id] = nil end
        print("[validate-335] runtime questDataOverrides entries set aside: " .. overrideCount)
        local after = snapshots.afterNormalized or {}
        local mismatches, compared = 0, 0
        for id, fields in pairs(after) do
            for _, key in ipairs(COMPILED_KEYS) do
                local got = ser(normalize(Q(id, key)))
                compared = compared + 1
                if got ~= fields[key] then
                    mismatches = mismatches + 1
                    if mismatches <= 10 then
                        print("compiled mismatch quest " .. tostring(id) .. " " .. key .. ": " .. got .. " vs " .. fields[key])
                    end
                end
            end
        end
        for id, v in pairs(saved) do overrides[id] = v end
        print("[validate-335] compiled round trip: " .. compared .. " quest fields compared, " .. mismatches .. " mismatches")
        check(mismatches == 0, "compiled quest fields differ from the corrected source (" .. mismatches .. ")")
        -- Public addon-side index only. No world export or player data is loaded.
        -- Keep blacklist state independent of compiled record presence.
        if os.getenv("NQ_STAGE3_PUBLIC_INDEX") == "1" and #failures == 0 then
            local function emitRanges(label, ids)
                table.sort(ids)
                local ranges, first, last = {}, nil, nil
                local function flush()
                    if first then
                        ranges[#ranges+1] = first == last and tostring(first) or (first.."-"..last)
                    end
                end
                for _, id in ipairs(ids) do
                    if last and id == last+1 then last = id
                    else flush(); first, last = id, id end
                end
                flush()
                print("NQ_STAGE3_INDEX "..label.." count="..#ids.." ranges="..#ranges)
                for i = 1, #ranges, 80 do
                    local chunk = {}
                    for j = i, math.min(i+79,#ranges) do chunk[#chunk+1] = ranges[j] end
                    print("NQ_STAGE3_RANGES "..label.." "..table.concat(chunk,","))
                end
                print("NQ_STAGE3_END "..label)
            end
            local ids, hidden, missing = {}, {}, {}
            for id in pairs(QuestieDB.QuestPointers) do ids[#ids+1] = id end
            for id, hide in pairs(QuestieCorrections.hiddenQuests) do
                if hide then
                    if QuestieDB.QuestPointers[id] then hidden[#hidden+1] = id
                    else missing[#missing+1] = id end
                end
            end
            emitRanges("compiled", ids)
            emitRanges("static_hidden_present", hidden)
            emitRanges("static_hidden_absent", missing)
            -- Ordered public level pairs from the effective query, with runtime
            -- overrides restored. IDs are in the preceding compiled ranges.
            -- Each record is 3 bytes: u8 minimum level, signed big-endian i16
            -- quest level (preserves -1 scaling). No private data is read.
            print("NQ_STAGE3_LEVEL_INDEX count="..#ids.." bytes_per_record=3")
            for i = 1, #ids, 100 do
                local chunk = {}
                for j = i, math.min(i+99,#ids) do
                    local required, quest = Q(ids[j], "requiredLevel"), Q(ids[j], "questLevel")
                    assert(type(required) == "number" and required == math.floor(required) and required >= 0 and required <= 255,
                        "invalid public minimum level at quest "..ids[j])
                    assert(type(quest) == "number" and quest == math.floor(quest) and quest >= -32768 and quest <= 32767,
                        "invalid public quest level at quest "..ids[j])
                    chunk[#chunk+1] = string.format("%02x%04x", required, quest % 65536)
                end
                print("NQ_STAGE3_LEVELS "..i.." "..table.concat(chunk))
            end
            print("NQ_STAGE3_LEVEL_END count="..#ids)
            -- Structural public query projection, independent of any private
            -- SQL selection. Keep nils explicit, retain objective categories,
            -- order and duplicate IDs; ordinary quest counts are not encoded
            -- in the compiled objective codec and must not be inferred here.
            local function scalar(v)
                if v == nil then return "-" end
                assert(type(v) == "number" and v == math.floor(v), "invalid structural scalar")
                return string.format("%.0f", v)
            end
            local function list(v, project)
                if v == nil then return "-" end
                assert(type(v) == "table", "invalid structural list")
                local parts, count = {}, 0
                for k in pairs(v) do
                    assert(type(k) == "number" and k >= 1 and k <= #v and k == math.floor(k), "non-dense structural list")
                    count = count + 1
                end
                assert(count == #v, "structural list has holes")
                for k = 1, #v do parts[k] = (project or scalar)(v[k]) end
                return #parts == 0 and "-" or table.concat(parts, ",")
            end
            local function groups(v)
                v = v or {}
                return list(v[1]).."/"..list(v[2]).."/"..list(v[3])
            end
            local function idOf(v) return scalar(v[1]) end
            local function hexName(v)
                if v == nil then return "-" end
                assert(type(v) == "string", "invalid public quest title")
                return (v:gsub(".", function(c) return string.format("%02x", string.byte(c)) end))
            end
            local function structuralRow(id)
                local objectives = Q(id, "objectives") or {}
                local kill = list(objectives[5], function(v) return scalar(v[2])..":"..list(v[1]):gsub(",", "+") end)
                local spells = list(objectives[6], function(v) return scalar(v[1])..":"..scalar(v[3]) end)
                local extra = Q(id, "extraObjectives")
                return table.concat({
                    scalar(id), hexName(Q(id, "name")),
                    groups(Q(id, "startedBy")), groups(Q(id, "finishedBy")),
                    list(objectives[1], idOf), list(objectives[2], idOf), list(objectives[3], idOf),
                    list(objectives[4]), kill, spells,
                    scalar(Q(id, "requiredRaces")), scalar(Q(id, "requiredClasses")),
                    scalar(Q(id, "zoneOrSort")), scalar(Q(id, "sourceItemId")),
                    list(Q(id, "requiredSourceItems")), list(Q(id, "preQuestSingle")),
                    list(Q(id, "preQuestGroup")), scalar(Q(id, "parentQuest")),
                    scalar(Q(id, "questFlags")), scalar(Q(id, "specialFlags")),
                    Q(id, "triggerEnd") and "1" or "0",
                    scalar(type(extra) == "table" and #extra or 0)
                }, "|")
            end
            print("NQ_STAGE3_STRUCT_INDEX count="..#ids.." columns=22 version=1")
            for i = 1, #ids, 20 do
                local chunk = {}
                for j = i, math.min(i+19,#ids) do chunk[#chunk+1] = structuralRow(ids[j]) end
                print("NQ_STAGE3_STRUCT "..i.." "..table.concat(chunk,";"))
            end
            print("NQ_STAGE3_STRUCT_END count="..#ids)
            -- Focused public-data diagnostic for the restored Alliance chain.
            -- No gameplay changes, private world data, or character data.
            for _, id in ipairs({344,1748,9023,9562,12580,17804,29611}) do
                local npc = QuestieDB.QueryNPCSingle
                local spawns = npc(id,"spawns") or {}
                local count = 0
                for _, points in pairs(spawns) do count = count + #points end
                print("NQ_ONYXIA_NPC "..id.."|"..hexName(npc(id,"name")).."|"..
                    list(npc(id,"questStarts")).."|"..list(npc(id,"questEnds")).."|"..count)
            end
            local bolvarSpawns=QuestieDB.QueryNPCSingle(1748,"spawns") or {}
            local bolvarPoint=bolvarSpawns[1519] and bolvarSpawns[1519][1]
            print("NQ_BOLVAR_MAP "..tostring(QuestieDB.QueryNPCSingle(1748,"zoneID")).."|"..
                (bolvarPoint and string.format("%.4f,%.4f",bolvarPoint[1],bolvarPoint[2]) or "-"))
            local item = QuestieDB.QueryItemSingle
            print("NQ_ONYXIA_ITEM 11446|"..hexName(item(11446,"name")).."|"..
                scalar(item(11446,"startQuest")).."|"..list(item(11446,"npcDrops")).."|"..
                list(item(11446,"objectDrops")).."|"..list(item(11446,"itemDrops")))

        end
    end

    if #failures > 0 then
        print(string.format("\27[31m[validate-335] FAILED: %d failure(s), %d check(s) passed\27[0m", #failures, passes))
        os.exit(1)
    end
    print(string.format("\27[32m[validate-335] PASS: %d checks\27[0m", passes))

    if exportOpts then
        if os.getenv("NQ_VALIDATE_SKIP_COMPILE") == "1" or not snapshots.afterNormalized then
            print("\27[31m[validate-335] export refused: compiled round trip did not run\27[0m")
            os.exit(1)
        end
        local ok, res = runExport(exportOpts, QuestieLoader:ImportModule("QuestieDB"),
            QuestieLoader:ImportModule("QuestieDB").QueryQuestSingle, levelCount)
        if not ok then
            for _, e in ipairs(res) do print("\27[31m" .. e .. "\27[0m") end
            print("\27[31m[validate-335] EXPORT FAILED: nothing written\27[0m")
            os.exit(1)
        end
        print("\27[32m[validate-335] effective export written: " .. #exportOpts.ids .. " quest(s) -> " .. res .. "\27[0m")
    end
    if v2Opts then
        if not snapshots.afterNormalized then
            print("\27[31m[validate-335] v2 export refused: compiled round trip did not run\27[0m")
            os.exit(1)
        end
        local QDB = QuestieLoader:ImportModule("QuestieDB")
        local ok, res = runExportV2(v2Opts, QDB, QDB.QueryQuestSingle, levelCount)
        if not ok then
            for _, e in ipairs(res) do print("\27[31m" .. e .. "\27[0m") end
            print("\27[31m[validate-335] V2 EXPORT FAILED\27[0m")
            os.exit(1)
        end
        print("\27[32m[validate-335] v2 export written (all compiled quests): " .. res .. "\27[0m")
    end
    if verifyOpts then
        if not snapshots.afterNormalized then
            print("\27[31m[validate-335] v2 verify refused: compiled round trip did not run\27[0m")
            os.exit(1)
        end
        local QDB = QuestieLoader:ImportModule("QuestieDB")
        local ok, res = runVerifyV2(verifyOpts, QDB, QDB.QueryQuestSingle, levelCount)
        if not ok then
            for _, e in ipairs(res) do print("\27[31m" .. e .. "\27[0m") end
            print("\27[31m[validate-335] V2 VERIFY FAILED (nothing written)\27[0m")
            os.exit(1)
        end
        print("\27[32m[validate-335] v2 verify PASS (read-only, nothing written)\27[0m")
    end
    if rtOpts then
        if not snapshots.afterNormalized then
            print("\27[31m[validate-335] v2 round trip refused: compiled round trip did not run\27[0m")
            os.exit(1)
        end
        local QDB = QuestieLoader:ImportModule("QuestieDB")
        local ok, res = runRoundTrip(QDB, QDB.QueryQuestSingle)
        if not ok then
            for _, e in ipairs(res) do print("\27[31m" .. e .. "\27[0m") end
            print("\27[31m[validate-335] V2 ROUND TRIP FAILED (nothing written)\27[0m")
            os.exit(1)
        end
        print("\27[32m[validate-335] v2 round trip PASS (read-only, nothing written)\27[0m")
    end
    if coverageOpts then
        if not snapshots.afterNormalized then
            print("\27[31m[validate-335] coverage refused: compiled round trip did not run\27[0m")
            os.exit(1)
        end
        local ok, res = runCoverage(coverageOpts, QuestieLoader:ImportModule("QuestieDB"),
            QuestieLoader:ImportModule("QuestieDB").QueryQuestSingle, levelCount)
        if not ok then
            for _, e in ipairs(res) do print("\27[31m" .. e .. "\27[0m") end
            print("\27[31m[validate-335] COVERAGE FAILED\27[0m")
            os.exit(1)
        end
        print("\27[32m[validate-335] coverage manifest written (private): " .. res .. "\27[0m")
    end
end

local ok, err = pcall(run)
if not ok then
    print("\27[31m[validate-335] ERROR: " .. tostring(err) .. "\27[0m")
    os.exit(1)
end
os.exit(0)
