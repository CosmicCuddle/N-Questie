-- Synthetic manager output through real loader/compiler. No runtime installation.
if not unpack then unpack = table.unpack end
tremove = table.remove

local function positiveBand(a, b)
    local result, bitValue = 0, 1
    while a > 0 and b > 0 do
        if a % 2 == 1 and b % 2 == 1 then result = result + bitValue end
        a = math.floor(a / 2)
        b = math.floor(b / 2)
        bitValue = bitValue * 2
    end
    return result
end
bit = {
    band = positiveBand,
    lshift = function(v, n) return v * (2 ^ n) end,
    rshift = function(v, n) return math.floor(v / (2 ^ n)) end,
}

local modules, callbacks = {}, {}
QuestieLoader = {
    CreateModule = function(_, name)
        modules[name] = modules[name] or {}
        return modules[name]
    end,
    ImportModule = function(_, name)
        modules[name] = modules[name] or {}
        return modules[name]
    end,
}
QuestieCompat = {
    Is335 = true, WOW_PROJECT_ID = 2,
    RegisterCorrection = function(kind, fn) callbacks[kind] = fn end,
}
Questie = {
    db = {profile = {debugEnabled = true}, global = {}},
    IsSoD = false, IsTBC = false, IsWotlk = true, DEBUG_INFO = "INFO",
    Error = function(_, ...) error("Questie error: " .. tostring((...)), 0) end,
    Warning = function(_, ...) error("Questie warning: " .. tostring((...)), 0) end,
    Debug = function() end,
}

-- The actual Questie schema, stream implementation, custom data and loader
-- are loaded; none of the compiler or stream methods is replaced.
assert(loadfile("Modules/QuestieStream.lua"))()
assert(loadfile("Database/questDB.lua"))()
local db = assert(modules.QuestieDB)
local keys = assert(db.questKeys)

db.questData = {[437] = {[keys.name]="Existing fixture"}}
db.npcKeys = {questStarts=10, questEnds=11}
db.objectKeys = {questStarts=2, questEnds=3}
db.npcData = {[7711]={[1]="Starter",[10]={437}},[7712]={[1]="Target A"},[7713]={[1]="Target B"}}
db.objectData = {[8811]={[1]="Object",[3]={437}}}
db.itemData = {[6611]={[1]="Item"}}
local candidates=assert(loadfile(assert(arg[1])))()
assert(NQuestieCustomQuestData==nil, "candidate executed as active addon")
NQuestieCustomQuestData={revision=1,quests=candidates}
assert(loadfile("Compat/NQuestieCustomQuestLoader.lua"))()
local npcs, objects = callbacks.npcData(), callbacks.objectData()
local updates=callbacks.questData()
for _,id in ipairs({920301,920302,920303}) do assert(updates[id], "loader refused "..id) end
assert(npcs[7711][10][1]==437 and #npcs[7711][10]==4)
assert(objects[8811][3][1]==437 and objects[8811][3][2]==920303)
assert(db.npcData[7711][10][2]==nil and db.objectData[8811][3][2]==nil)
assert(loadfile("Database/compiler.lua"))()
local compiler=assert(modules.DBCompiler)
local types,order=db.questCompilerTypes,db.questCompilerOrder
local binary,pointers=compiler:CompileTable(updates,types,order,keys)
local co=coroutine.create(function() return compiler:GetDBHandle(binary,pointers,compiler:BuildSkipMap(types,order)) end)
local handle
for i=1,10000 do
    local ok,v=coroutine.resume(co);assert(ok,v)
    if coroutine.status(co)=="dead" then handle=v;break end
end
assert(handle)
local kill=handle.QuerySingle(920301,"objectives")
local item=handle.QuerySingle(920302,"objectives")
local go=handle.QuerySingle(920303,"objectives")
assert(#kill[1]==2 and kill[1][1][1]==7712 and kill[1][2][1]==7713)
assert(item[3][1][1]==6611 and go[2][1][1]==8811)
assert(handle.QuerySingle(920303,"finishedBy")[2][1]==8811)
if arg[2]=="linear-chain" then
    assert(handle.QuerySingle(920301,"preQuestSingle")==nil)
    local second=handle.QuerySingle(920302,"preQuestSingle")
    local third=handle.QuerySingle(920303,"preQuestSingle")
    assert(second and #second==1 and second[1]==920301)
    assert(third and #third==1 and third[1]==920302)
    for _,id in ipairs({920301,920302,920303}) do
        assert(handle.QuerySingle(id,"preQuestGroup")==nil)
        assert(handle.QuerySingle(id,"parentQuest")==nil)
        assert(handle.QuerySingle(id,"nextQuestInChain")==nil)
    end
    print("NQ_MANAGER_LINEAR_CHAIN_LOADER_COMPILER_PASS quests=3 prerequisites=2")
end
print("NQ_MANAGER_ORDINARY_LOADER_COMPILER_PASS kill,item,gameobject")
