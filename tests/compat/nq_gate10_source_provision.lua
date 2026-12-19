-- Gate10 (quests 1207-1209): synthetic, offline contract tests for the
-- all-or-nothing source provisioning in Compat/NQuestieCustomQuestLoader.lua.
-- Uses the real loader, the real Compat/NQuestieCustomQuestData.lua and the
-- real Questie key schemas against an in-memory QuestieDB stub.
-- No client, SavedVariables, SQL, server or package. NOT an in-game test.
local loaderPath = os.getenv("NQ_LOADER_PATH") or "Compat/NQuestieCustomQuestLoader.lua"
local dataPath = os.getenv("NQ_DATA_PATH") or "Compat/NQuestieCustomQuestData.lua"

Questie = {IsSoD = false, IsWotlk = true, IsTBC = false}
local schema = {}
QuestieLoader = {
    ImportModule = function(_, n) schema[n] = schema[n] or {} return schema[n] end,
    CreateModule = function(_, n) schema[n] = schema[n] or {} return schema[n] end,
}
for _, f in ipairs({"Database/questDB.lua", "Database/npcDB.lua", "Database/objectDB.lua", "Database/itemDB.lua"}) do
    assert(loadfile(f))()
end
local S = schema.QuestieDB
local QK, NK, OK, IK = S.questKeys, S.npcKeys, S.objectKeys, S.itemKeys

local NEW_QUESTS = {1207, 1208, 1209}
local SOURCES = {npcs = {1209, 3506, 3526, 3677}, objects = {2013}, items = {160, 161, 162, 166, 167}}
local DBNAME = {npcs = "npcData", objects = "objectData", items = "itemData"}

local checks = 0
local function check(label, ok)
    checks = checks + 1
    if not ok then error("FAIL " .. checks .. ": " .. label, 0) end
    print("PASS " .. checks .. ": " .. label)
end

local function deepcopy(v)
    if type(v) ~= "table" then return v end
    local o = {}
    for k, x in pairs(v) do o[k] = deepcopy(x) end
    return o
end

local function loadData()
    NQuestieCustomQuestData = nil
    assert(loadfile(dataPath))()
    return NQuestieCustomQuestData
end
local baseData = deepcopy(loadData())

local sameTables
local function count(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end

-- opts: order (list of group names), mutate(data), preDb(db), raw437 (default true)
local function run(opts)
    opts = opts or {}
    local data = deepcopy(baseData)
    if opts.mutate then opts.mutate(data) end
    local db = {
        questKeys = QK, npcKeys = NK, objectKeys = OK, itemKeys = IK,
        questData = {}, npcData = {
            [2121] = {[NK.name] = "Existing 2001 giver"},
            [1868] = {[NK.name] = "Existing 2001 objective A"},
            [1869] = {[NK.name] = "Existing 2001 objective B"},
            [3393] = {[NK.name] = "Existing drop source"},
        }, objectData = {}, itemData = {},
    }
    if opts.raw437 ~= false then db.questData[437] = {[QK.name] = "Existing prerequisite"} end
    if opts.preDb then opts.preDb(db) end
    local before = deepcopy(db)
    local callbacks = {}
    QuestieLoader = {ImportModule = function(_, n) assert(n == "QuestieDB") return db end}
    QuestieCompat = {Is335 = true, RegisterCorrection = function(kind, fn)
        callbacks[kind] = callbacks[kind] or {}
        table.insert(callbacks[kind], fn)
    end}
    NQuestieCustomQuestData = data
    assert(loadfile(loaderPath))()
    LAST_RUN = {db = db, callbacks = callbacks}
    local results = {}
    for _, group in ipairs(opts.order or {"questData", "npcData", "objectData"}) do
        results[group] = {}
        for _, fn in ipairs(callbacks[group] or {}) do
            for id, row in pairs(fn()) do results[group][id] = row end
        end
    end
    -- second invocation must be stable (memoized, no re-provisioning)
    local again = callbacks.questData and callbacks.questData[1]() or {}
    -- removing a record after the first approval must not change memoized output
    local saved = data.quests[1207]
    data.quests[1207] = nil
    local again2 = callbacks.questData and callbacks.questData[1]() or {}
    data.quests[1207] = saved
    return {db = db, before = before, results = results, again = again,
        memoSame = sameTables(again, again2), callbacks = callbacks}
end

local function questsApproved(r)
    for _, id in ipairs(NEW_QUESTS) do if not r.results.questData[id] then return false end end
    return true
end
local function noneApproved(r)
    for _, id in ipairs(NEW_QUESTS) do if r.results.questData[id] then return false end end
    return true
end
local function sourcesWritten(r)
    for kind, ids in pairs(SOURCES) do
        for _, id in ipairs(ids) do if type(r.db[DBNAME[kind]][id]) ~= "table" then return false end end
    end
    return true
end
function sameTables(a, b)
    if type(a) ~= type(b) then return false end
    if type(a) ~= "table" then return a == b end
    for k, v in pairs(a) do if not sameTables(v, b[k]) then return false end end
    for k in pairs(b) do if a[k] == nil then return false end end
    return true
end
local function sourcesUntouched(r)
    for _, name in ipairs({"npcData", "objectData", "itemData"}) do
        if not sameTables(r.db[name], r.before[name]) then return false end
    end
    return true
end

-- 1. Data shape
check("data revision bumped to 12", baseData.revision == 12)
local allowed = {
    npcs = {name=1, minLevel=1, maxLevel=1, rank=1, factionID=1, npcFlags=1, zoneID=1, spawns=1},
    objects = {name=1, zoneID=1, spawns=1},
    items = {name=1, class=1, subClass=1, npcDrops=1, objectDrops=1},
}
local onlyVisible, counts = true, {}
for kind, rows in pairs(baseData.sources) do
    counts[kind] = count(rows)
    for _, row in pairs(rows) do
        for field in pairs(row) do if not allowed[kind][field] then onlyVisible = false end end
    end
end
check("sources: exactly 4 NPC / 1 object / 5 item records", counts.npcs == 4 and counts.objects == 1 and counts.items == 5 and count(baseData.sources) == 3)
check("sources carry only allow-listed player-visible fields", onlyVisible)
local zoneKeyed = true
for _, kind in ipairs({"npcs", "objects"}) do
    for _, row in pairs(baseData.sources[kind]) do
        if type(row.spawns) ~= "table" or count(row.spawns) ~= 1 or type(row.spawns[17]) ~= "table" then zoneKeyed = false end
    end
end
check("all spawns zone-keyed under zone 17", zoneKeyed)
check("exactly 6 approved records (2001 + 1207-1209 + restored pair)", count(baseData.quests) == 6 and baseData.quests[2001] and baseData.quests[1207] and baseData.quests[1208] and baseData.quests[1209] and baseData.quests[109681] and baseData.quests[109684])

-- 2. Every correction-group order
local orders = {
    {"questData", "npcData", "objectData"}, {"questData", "objectData", "npcData"},
    {"npcData", "questData", "objectData"}, {"npcData", "objectData", "questData"},
    {"objectData", "questData", "npcData"}, {"objectData", "npcData", "questData"},
}
local reference
for _, order in ipairs(orders) do
    local r = run({order = order})
    local label = table.concat(order, ">")
    check(label .. ": 1207-1209 and 2001 approved, all 10 sources provisioned",
        questsApproved(r) and r.results.questData[2001] ~= nil and sourcesWritten(r))
    local giver = r.results.npcData[1209]
    local ok = giver and #giver[NK.questStarts] == 3 and #giver[NK.questEnds] == 3
    check(label .. ": quest giver gets 3 start and 3 end links", ok)
    if not reference then reference = r.results else
        check(label .. ": identical results to first order", sameTables(reference, r.results))
    end
    check(label .. ": repeated callback is memoized and stable", sameTables(r.again, r.results.questData) and r.memoSame)
end
local r0 = run()
check("1209 objectives keep item order 160,161,162",
    sameTables(r0.results.questData[1209][QK.objectives][3], {{160}, {161}, {162}}))
check("1208 uses object-dropped item 167", sameTables(r0.results.questData[1208][QK.objectives][3], {{167}}))
check("2001 record unchanged by provisioning", sameTables(run({mutate = function(d) d.sources = nil; d.quests[1207], d.quests[1208], d.quests[1209] = nil, nil, nil end}).results.questData[2001], r0.results.questData[2001]))
check("existing NPC 3393 not rewritten", sameTables(r0.db.npcData[3393], r0.before.npcData[3393]))
for _, id in ipairs(SOURCES.npcs) do
    check("provisioned NPC " .. id .. " has verified elite rank", r0.db.npcData[id][NK.rank] == 1)
end
local function fairmountFixture(db)
    db.npcData[3393] = {[NK.name] = "Captain Fairmount", [NK.rank] = 0,
        [NK.spawns] = {[17] = {{61.85,54.65}}}}
end
local elite = run({preDb = fairmountFixture})
check("Fairmount only receives rank field correction",
    sameTables(elite.results.npcData[3393], {[NK.rank] = 1}))
check("Fairmount raw row and coordinates unchanged",
    sameTables(elite.db.npcData[3393], elite.before.npcData[3393]))
local future = run({preDb = function(db)
    fairmountFixture(db); db.npcData[3393][NK.rank] = 2
end})
check("Fairmount unexpected rank remains unchanged", future.results.npcData[3393] == nil)
local rejected = run({preDb = fairmountFixture, mutate = function(d) d.sources.items[162] = nil end})
check("rejected pilot does not alter inherited Fairmount", rejected.results.npcData[3393] == nil)

-- 3. Removing each source record: whole batch rejected, nothing written, 2001 kept
for kind, ids in pairs(SOURCES) do
    for _, id in ipairs(ids) do
        local r = run({mutate = function(d) d.sources[kind][id] = nil end})
        check("remove " .. kind .. " record #" .. _ .. ": 1207-1209 rejected, no source written, 2001 kept",
            noneApproved(r) and sourcesUntouched(r) and r.results.questData[2001] ~= nil)
    end
end

-- 4. Collision for every source ID and every new quest ID
for kind, ids in pairs(SOURCES) do
    for i, id in ipairs(ids) do
        local r = run({preDb = function(db) db[DBNAME[kind]][id] = {[1] = "Pre-existing row"} end})
        check("collision " .. kind .. " #" .. i .. ": batch rejected, existing row untouched, 2001 kept",
            noneApproved(r) and sourcesUntouched(r) and r.db[DBNAME[kind]][id][1] == "Pre-existing row"
            and r.results.questData[2001] ~= nil)
    end
end
for _, qid in ipairs(NEW_QUESTS) do
    local r = run({preDb = function(db) db.questData[qid] = {[QK.name] = "Pre-existing quest"} end})
    check("collision quest " .. qid .. ": whole batch rolled back, no source written, 2001 kept",
        noneApproved(r) and sourcesUntouched(r) and r.results.questData[2001] ~= nil
        and r.db.questData[qid][QK.name] == "Pre-existing quest")
end

-- Part54 adversarial checks are opt-in, so the normal 68-check suite
-- remains unchanged. Run each negative case independently with:
--   NQ_GATE10_ADVERSARIAL=full_collision lua5.1 tests/compat/nq_gate10_source_provision.lua
--   NQ_GATE10_ADVERSARIAL=write_fault lua5.1 tests/compat/nq_gate10_source_provision.lua
-- Both are expected to FAIL on the initial #457 loader; do not claim PASS
-- until a corrected loader rejects invalid batches without partial writes.
local adversarial = os.getenv("NQ_GATE10_ADVERSARIAL")
if adversarial == "full_collision" then
    -- Part54 RED regression witness (invented in-memory rows only):
    -- If *all* source IDs are already occupied before the first callback,
    -- source-batch validation fails, yet existence-only quest validation must NOT
    -- admit the three unverified candidates through those occupied source rows.
    -- This distinguishes a full collision from older one-at-a-time collisions,
    -- which incidentally rejected the quests because nine sources were still absent.
    local fullyOccupied = run({preDb = function(db)
        for kind, ids in pairs(SOURCES) do
            for _, id in ipairs(ids) do
                db[DBNAME[kind]][id] = {[1] = "Synthetic occupied, unverified source"}
            end
        end
    end})
    check("all ten source IDs preoccupied: reject all three Gate10 quests, preserve 2001 and raw sources",
        noneApproved(fullyOccupied) and sourcesUntouched(fullyOccupied)
        and fullyOccupied.results.questData[2001] ~= nil)


elseif adversarial == "write_fault" then
    -- A fabricated host throws *on the second NPC source insertion*.
    -- This proves whether a mid-provision failure can strand the first row.
    -- The source table is a local fixture, never the player's saved database.
    local captured, originalNpcData, attemptedWrites
    attemptedWrites = 0
    local success = pcall(function()
        run({preDb = function(db)
            captured = db
            originalNpcData = deepcopy(db.npcData)
            setmetatable(db.npcData, {__newindex = function(t, id, value)
                attemptedWrites = attemptedWrites + 1
                if attemptedWrites == 2 then error("synthetic write interruption") end
                rawset(t, id, value)
            end})
        end})
    end)
    check("second-write failure leaves no source rows partially inserted",
        not success and attemptedWrites == 2 and captured ~= nil
        and sameTables(captured.npcData, originalNpcData)
        and count(captured.itemData) == 0 and count(captured.objectData) == 0)
elseif adversarial ~= nil and adversarial ~= "" then
    error("unknown NQ_GATE10_ADVERSARIAL mode: " .. tostring(adversarial))
end

-- 4b. Fail-closed guard (always run). Covers the preoccupied-source and
-- interrupted-write cases from the Part54 review plus retries and admission faults.
local function occupyAll(db)
    for kind, ids in pairs(SOURCES) do
        for _, id in ipairs(ids) do db[DBNAME[kind]][id] = {[1] = "Synthetic occupied row"} end
    end
end
local extraQuest = 99001
local function withExtraQuest(d)
    d.quests[extraQuest] = {name = "Synthetic unrelated quest", requiredLevel = 1, questLevel = 2,
        zoneOrSort = 130, requiredRaces = 0, questFlags = 0,
        startedByNpcs = {2121}, finishedByNpcs = {2121}, killNpcs = {1868}}
end
local fc = run({preDb = occupyAll, mutate = withExtraQuest})
check("fail-closed: all ten preoccupied rejects 1207-1209, keeps 2001 and an unrelated quest, rows untouched",
    noneApproved(fc) and sourcesUntouched(fc) and fc.results.questData[2001] ~= nil
    and fc.results.questData[extraQuest] ~= nil)
check("fail-closed: occupied giver gets no Gate10 relations", fc.results.npcData[1209] == nil)
for _, case in ipairs({
    {"unknown source group", function(d) d.sources.quests = {} end},
    {"source group not a table", function(d) d.sources.items = true end},
    {"invalid row", function(d) d.sources.npcs[3506].spawns[17][1][1] = 101 end},
}) do
    local r = run({preDb = occupyAll, mutate = function(d) withExtraQuest(d) case[2](d) end})
    check("fail-closed with all rows preoccupied (" .. case[1] .. "): 1207-1209 rejected, 2001 and unrelated quest kept",
        noneApproved(r) and sourcesUntouched(r) and r.results.questData[2001] ~= nil
        and r.results.questData[extraQuest] ~= nil)
end
local nt = run({preDb = occupyAll, mutate = function(d) withExtraQuest(d) d.sources = 5 end})
check("unreadable sources declaration: every custom quest except frozen 2001 rejected (documented fail-closed)",
    noneApproved(nt) and sourcesUntouched(nt) and nt.results.questData[2001] ~= nil
    and nt.results.questData[extraQuest] == nil)
local un = run({mutate = withExtraQuest})
check("unrelated custom quest also approved on the success path", questsApproved(un) and un.results.questData[extraQuest] ~= nil)

-- Interrupted write: every write position, then a clean retry.
local totalWrites = 10
for failAt = 1, totalWrites do
    local captured, writes, armed = nil, 0, true
    local okRun = pcall(function()
        run({preDb = function(db)
            captured = db
            for _, name in ipairs({"npcData", "objectData", "itemData"}) do
                setmetatable(db[name], {__newindex = function(t, id, value)
                    writes = writes + 1
                    if armed and writes == failAt then error("synthetic write interruption") end
                    rawset(t, id, value)
                end})
            end
        end})
    end)
    local clean = captured and count(captured.objectData) == 0 and count(captured.itemData) == 0
        and count(captured.npcData) == 4
    check("write fault at write " .. failAt .. "/10: error raised, no source row left behind", not okRun and clean)
end
do
    -- Retry on the same loaded loader after a transient write fault.
    local armed = true
    pcall(function()
        run({preDb = function(db)
            setmetatable(db.itemData, {__newindex = function(t, id, value)
                if armed then error("synthetic write interruption") end
                rawset(t, id, value)
            end})
        end})
    end)
    armed = false
    local db, cb = LAST_RUN.db, LAST_RUN.callbacks
    local okRetry, res = pcall(cb.questData[1])
    check("retry after transient write fault stays fail-closed: no Gate10 quest, no source row, 2001 kept",
        okRetry and res[1207] == nil and res[1208] == nil and res[1209] == nil and res[2001]
        and count(db.itemData) == 0 and count(db.objectData) == 0 and count(db.npcData) == 4)
    local okAgain, again = pcall(cb.npcData[1])
    check("later source callback after the fault writes nothing and still rejects 1207-1209",
        okAgain and count(db.itemData) == 0 and count(db.objectData) == 0 and count(db.npcData) == 4
        and again[1209] == nil and LAST_RUN.callbacks.questData[1]()[1207] == nil)
end

-- Fault during admission (after source rows were written): rollback and re-raise; retry stays fail-closed.
do
    local captured, armed = nil, true
    local okRun = pcall(function()
        run({preDb = function(db)
            captured = db
            setmetatable(db.questData, {__index = function(_, id)
                if armed and rawget(db.npcData, 1209) ~= nil then error("synthetic admission fault") end
                return nil
            end})
        end})
    end)
    check("admission fault after writes: error raised and every source row rolled back",
        not okRun and captured and count(captured.objectData) == 0 and count(captured.itemData) == 0
        and count(captured.npcData) == 4)
    armed = false
    local okRetry, res = pcall(LAST_RUN.callbacks.questData[1])
    check("retry after admission fault stays fail-closed: 1207-1209 rejected, 2001 kept, no source row",
        okRetry and res[1207] == nil and res[1208] == nil and res[1209] == nil and res[2001]
        and count(captured.itemData) == 0 and count(captured.objectData) == 0 and count(captured.npcData) == 4)
end
-- Fault while admitting the remaining quests after a failed batch: the error
-- propagates and no partial memo is cached for the next callback.
do
    local armed = true
    local okRun = pcall(function()
        run({preDb = function(db)
            occupyAll(db)
            setmetatable(db.questData, {__index = function(_, id)
                if armed then error("synthetic fallback admission fault") end
                return nil
            end})
        end})
    end)
    armed = false
    local okRetry, res = pcall(LAST_RUN.callbacks.questData[1])
    check("fault during fail-closed admission: error raised, retry recomputes 2001 and keeps 1207-1209 rejected",
        not okRun and okRetry and res[2001] ~= nil and res[1207] == nil and res[1208] == nil and res[1209] == nil
        and count(LAST_RUN.db.npcData) == 8 and count(LAST_RUN.db.objectData) == 1
        and count(LAST_RUN.db.itemData) == 5 and LAST_RUN.db.npcData[1209][1] == "Synthetic occupied row")
end
-- 5. Invalid batch content
local invalid = {
    {"unknown field", function(d) d.sources.npcs[1209].lootid = 1 end},
    {"coordinate > 100", function(d) d.sources.npcs[3506].spawns[17][1][1] = 100.5 end},
    {"spawn point with extra key", function(d) d.sources.npcs[3526].spawns[17][1].z = 1 end},
    {"sparse spawn list", function(d) d.sources.npcs[3677].spawns[17][30] = {1, 1} end},
    {"spawn list with non-index key", function(d) d.sources.objects[2013].spawns[17].extra = {1, 1} end},
    {"spawn point with 3 coordinates", function(d) d.sources.npcs[1209].spawns[17][1] = {1, 2, 3} end},
    {"flat (not zone-keyed) spawns", function(d) d.sources.objects[2013].spawns = {{50, 50}} end},
    {"unresolved item drop", function(d) d.sources.items[162].npcDrops = {999999} end},
    {"item without any drop source", function(d) d.sources.items[166].npcDrops = nil end},
    {"minLevel > maxLevel", function(d) d.sources.npcs[3677].minLevel = 30 end},
    {"unknown source group", function(d) d.sources.quests = {} end},
    {"unused extra source", function(d) d.sources.npcs[3394000] = {name = "Unused", minLevel = 1, maxLevel = 1, zoneID = 17, spawns = {[17] = {{1, 1}}}} end},
}
local nodrop = run({mutate = function(d) d.sources.items[166].npcDrops = nil; d.sources.npcs[3677] = nil end})
check("item without any drop source rejected even when batch is otherwise closed",
    noneApproved(nodrop) and sourcesUntouched(nodrop))
for _, case in ipairs(invalid) do
    local r = run({mutate = case[2]})
    check("invalid batch (" .. case[1] .. "): rejected all-or-nothing, 2001 kept",
        noneApproved(r) and sourcesUntouched(r) and r.results.questData[2001] ~= nil)
end

-- 6. Existing 2001 / 437 behaviour
local r437 = run({raw437 = false})
check("2001 still approved without raw 437; Gate10 batch unaffected",
    r437.results.questData[2001] ~= nil and questsApproved(r437) and r437.db.questData[437] == nil)
local raw2001 = run({preDb = function(db) db.questData[2001] = {[QK.name] = "Raw 2001"} end})
check("2001 exception with raw 2001 row present; Gate10 batch unaffected",
    raw2001.results.questData[2001] ~= nil and questsApproved(raw2001))
local no2001 = run({mutate = function(d) d.quests[2001].preQuestSingle = {438} end, raw437 = false})
check("non-exact 2001 with missing prerequisite rejected", no2001.results.questData[2001] == nil and questsApproved(no2001))

-- 7. No sources table: behaves as before (quests needing them rejected, nothing written)
local nosrc = run({mutate = function(d) d.sources = nil end})
check("without sources table: 1207-1209 rejected, nothing written, 2001 kept",
    noneApproved(nosrc) and sourcesUntouched(nosrc) and nosrc.results.questData[2001] ~= nil)

print("ALL " .. checks .. " GATE10 SOURCE-PROVISION CHECKS PASS")
print("NOT TESTED: in-game display, map coordinates, drops, IP/phase gating, real compiler round-trip.")
