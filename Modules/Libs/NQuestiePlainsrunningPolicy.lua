-- Candidate display policy for the approved Plainsrunning chain.
-- No game API calls, mutation, persistence, or registration here.
-- A runtime adapter must supply current character-bound evidence.
-- Unknown evidence cannot promote an available quest marker.
local function New(manifest)
    local quests=manifest.quests
    local policy={}
    local function rewarded(s,id)
        return type(s.rewarded)=="table" and s.rewarded[id]==true
    end
    function policy.Evaluate(id,s)
        local q=quests[id]
        if not q then return "unknown","not-plainsrunning" end
        if type(s)~="table" then return "locked","unverified" end
        if (type(s.accepted)=="table" and s.accepted[id]==true) or rewarded(s,id) then
            return "protected","active-or-history"
        end
        if type(s.accepted)~="table" or s.accepted[id]~=false
            or type(s.rewarded)~="table" or s.rewarded[id]~=false then
            return "locked","quest-status-unverified"
        end
        if s.raceMask~=32 or type(s.level)~="number" or s.level~=math.floor(s.level)
            or s.level<q.minLevel or s.level>255 then return "locked","race-or-level" end
        -- A breadcrumb is optional; never require its reward for 91000.
        -- The server suppresses breadcrumb offers once its target progresses.
        if q.optionalBreadcrumbFor then
            local target=q.optionalBreadcrumbFor
            if type(s.accepted)~="table" or s.accepted[target]~=false
                or type(s.rewarded)~="table" or s.rewarded[target]~=false then
                return "locked","breadcrumb-target-progress-or-unknown"
            end
        end
        for _, prerequisite in ipairs(q.rewardedAll or {}) do
            if not rewarded(s,prerequisite) then return "locked","prerequisite-unverified-or-missing" end
        end
        if q.dialogueGate then
            local parent=q.dialogueGate.parent
            local parentKnown=rewarded(s,parent)
                or (type(s.activeOrComplete)=="table" and s.activeOrComplete[parent]==true)
            if not parentKnown then return "locked","parent-unverified-or-missing" end
            -- Only an explicitly verified, current native offer for this exact
            -- quest is sufficient here. Never infer a persisted receipt from
            -- gossip clicks, another trial, objective counts, or local history.
            if type(s.nativeOffers)~="table" or s.nativeOffers[id]~=true then
                return "locked","dialogue-unverified"
            end
        end
        return "not-blocked","reviewed-display-predicate-passed"
    end

    -- Real interaction destinations for accepted scripted objectives only.
    -- Completion is supplied by native quest-log evidence, never set here.
    -- Return no guidance when objective status is missing or ambiguous.
    function policy.InteractionNpc(id,index,s)
        local q=quests[id]
        if not q or type(s)~="table" or type(s.accepted)~="table" or s.accepted[id]~=true
            or type(s.objectiveComplete)~="table" or type(s.objectiveComplete[id])~="table"
            or type(index)~="number" or index~=math.floor(index) then return nil end
        local objective=q.objectives[index]
        local completed=s.objectiveComplete[id]
        if not objective or objective.kind~="scriptedCredit" or completed[index]~=false then return nil end
        if objective.requiresObjective and completed[objective.requiresObjective]~=true then return nil end
        return objective.interactionNpc
    end
    return policy
end
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").NewPolicy=New
end
return New
