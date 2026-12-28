-- Event-driven bridge for the existing native evidence reader and offer filter.
-- Caller installs only after the ten-record database admission is verified.
-- No independent IP policy, quest acceptance, or SavedVariables mutations.
local function New(api,evidence,policy,offers,journey,ready)
    local owner={}
    local world,closed,requested,scheduled,pending=false,false,false,false,false
    local epoch=0
    local state
    local function schedule(delay)
        if scheduled or closed or not world or not pending then return end
        scheduled=true
        local token=epoch
        api.After(delay or 0.25,function()
            if token~=epoch then return end
            scheduled=false
            if closed or not world or not pending then return end
            if not ready() or not offers.RefreshProgressionOffers() then schedule(2);return end
            pending=false
            journey:RefreshProgressionSuggestions()
        end)
    end
    local function refresh()
        state=evidence.Read()
        pending=true;schedule()
    end
    local function request()
        evidence.InvalidateRewards()
        requested=false
        local ok,result=pcall(api.QueryQuestsCompleted)
        requested=ok and result~=false
        refresh()
    end
    function owner.OnEvent(event)
        if closed then return end
        if event=="PLAYER_ENTERING_WORLD" then
            epoch=epoch+1;scheduled=false;world=evidence.BeginSession()
            if world then request() end
        elseif event=="PLAYER_LEAVING_WORLD" or event=="PLAYER_LOGOUT" then
            epoch=epoch+1;world=false;state=nil;requested=false;scheduled=false;pending=false
            evidence.Reset()
            if event=="PLAYER_LOGOUT" then closed=true end
        elseif world and event=="QUEST_QUERY_COMPLETE" and requested then
            requested=false
            evidence.OnRewardQueryComplete()
            refresh()
        elseif world and event=="QUEST_LOG_UPDATE" then
            local previous=state
            state=evidence.Read()
            -- A removed accepted pilgrimage quest may have been rewarded or
            -- abandoned; do not infer which. Ask native reward history again.
            local removed=false
            if previous and previous.accepted and state and state.accepted then
                for id,accepted in pairs(previous.accepted) do
                    if accepted==true and state.accepted[id]==false then removed=true;break end
                end
            elseif previous and not state then
                evidence.InvalidateRewards()
            elseif not previous and state then
                removed=true
            end
            if removed then request() else pending=true;schedule() end
        elseif world and event=="PLAYER_LEVEL_UP" then refresh()
        end
    end
    function owner.Evaluate(id)
        -- Read current identity/status, never use cached data for another player.
        return policy.Evaluate(id,world and evidence.Read() or nil)
    end
    function owner.InteractionNpc(id,index)
        return policy.InteractionNpc(id,index,world and evidence.Read() or nil)
    end
    local installed=false
    function owner.Install()
        if installed then return true end
        if not offers.SetPlainsrunningOfferPredicate(owner.Evaluate) then return false end
        installed=true
        return true
    end
    return owner
end
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").NewRuntime=New
end
return New
