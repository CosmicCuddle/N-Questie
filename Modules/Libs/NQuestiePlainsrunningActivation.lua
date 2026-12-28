-- Final client activation boundary for the Plainsrunning runtime.
-- Called by the 335 development addon only when its complete data batch is
-- configured. Native APIs are injected by the caller; no global hooks.
local function Install(owner,api,manifest,newEvidence,newPolicy,newRuntime,offers,quest,journey,ready)
    if owner.plainsrunning then return owner.plainsrunning end
    if not api.Is335 or type(manifest)~="table" or type(manifest.quests)~="table"
        or type(api.CreateFrame)~="function" or type(api.After)~="function"
        or type(api.QueryQuestsCompleted)~="function"
        or type(api.GetQuestsCompleted)~="function"
        or type(quest.SetPlainsrunningInteractionResolver)~="function"
        or type(offers.SetPlainsrunningOfferPredicate)~="function" then return nil end
    for _,key in ipairs({"UnitGUID","UnitRace","UnitLevel","GetNumQuestLogEntries",
        "GetQuestLogTitle","GetNumQuestLeaderBoards","GetQuestLogLeaderBoard"}) do
        if type(api[key])~="function" then return nil end
    end
    local evidence=newEvidence(api,manifest)
    local policy=newPolicy(manifest)
    local runtime=newRuntime(api,evidence,policy,offers,journey,ready)
    if not runtime.Install() then return nil end
    if not quest.SetPlainsrunningInteractionResolver(runtime.InteractionNpc) then
        offers.SetPlainsrunningOfferPredicate(nil)
        return nil
    end
    local frame=api.CreateFrame("Frame")
    frame:SetScript("OnEvent",function(_,event)
        runtime.OnEvent(event)
        if event=="PLAYER_LOGOUT" then
            frame:UnregisterAllEvents()
            frame:SetScript("OnEvent",nil)
        end
    end)
    for _,event in ipairs({"PLAYER_ENTERING_WORLD","PLAYER_LEAVING_WORLD","PLAYER_LOGOUT",
        "QUEST_QUERY_COMPLETE","QUEST_LOG_UPDATE","PLAYER_LEVEL_UP"}) do
        frame:RegisterEvent(event)
    end
    owner.plainsrunning=runtime
    return runtime
end
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").InstallRuntime=Install
end
return Install
