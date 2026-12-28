-- Called after the real compiled database is initialized and before the
-- first quest drawing pass. A missing native API or failed batch never
-- enables speculative offers.
if not QuestieCompat or not QuestieCompat.Is335 then return end
local module=QuestieLoader:ImportModule("NQuestiePlainsrunning")
function module.StartClient()
    if not QuestieCompat.NQuestiePlainsrunningConfigured then return false end
    if module.private.plainsrunning then return true end
    local offers=QuestieLoader:ImportModule("AvailableQuests")
    local quest=QuestieLoader:ImportModule("QuestieQuest")
    local db=QuestieLoader:ImportModule("QuestieDB")
    local journey=QuestieLoader:ImportModule("QuestieJourney")
    -- Protect offers before checking admission, including corrupted caches.
    if not offers.SetPlainsrunningOfferPredicate(function() return "locked" end) then return false end
    for id,record in pairs(module.Manifest.quests) do
        local ok,name=pcall(db.QueryQuestSingle,id,"name")
        if not ok or name~=record.name then return false end
    end
    local api={Is335=true,CreateFrame=CreateFrame,After=QuestieCompat.C_Timer.After,
        QueryQuestsCompleted=QueryQuestsCompleted,GetQuestsCompleted=GetQuestsCompleted,
        UnitGUID=UnitGUID,UnitRace=UnitRace,UnitLevel=UnitLevel,
        GetNumQuestLogEntries=GetNumQuestLogEntries,GetQuestLogTitle=GetQuestLogTitle,
        GetNumQuestLeaderBoards=GetNumQuestLeaderBoards,GetQuestLogLeaderBoard=GetQuestLogLeaderBoard}
    local runtime=module.InstallRuntime(module.private,api,module.Manifest,module.NewEvidence,module.NewPolicy,
        module.NewRuntime,offers,quest,journey,function()
            return Questie.started and not InCombatLockdown()
        end)
    if not runtime then
        offers.SetPlainsrunningOfferPredicate(function() return "locked" end)
        return false
    end
    -- Questie's database compilation can finish after the initial world event.
    if IsLoggedIn and IsLoggedIn() then runtime.OnEvent("PLAYER_ENTERING_WORLD") end
    return true
end
