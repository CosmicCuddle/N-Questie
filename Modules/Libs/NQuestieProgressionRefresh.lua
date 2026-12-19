-- Optional development bridge. No activation or listener until Install is
-- explicitly called with an approved evaluator. No per-frame timer.
local function new(service,offers,journey,after,ready)
    local owner={}
    local evaluator,scheduled,pending,stopped=nil,false,false,false
    local lastSignature
    local function signature(state)
        if not state then return "unknown" end
        return table.concat({state.character,state.realm,tostring(state.raw),tostring(state.effective),
            tostring(state.limit),tostring(state.enabled),tostring(state.rewardMask),tostring(state.compoundMask)},"\031")
    end
    local function schedule(delay)
        if scheduled or stopped or not pending then return end
        scheduled=true
        after(delay,function()
            scheduled=false
            if stopped or not pending then return end
            if not ready() or not offers.RefreshProgressionOffers() then
                schedule(2)
                return
            end
            pending=false
            journey:RefreshProgressionSuggestions()
        end)
    end
    local function changed(state,reason)
        if reason=="stopped" then
            -- May be logout or temporary identity loss. No retry loop until
            -- a fresh session/world-ready/verification event resumes it.
            stopped=true;pending=false;lastSignature=nil
            return
        end
        if reason=="world-leaving" then
            stopped=true;pending=true;lastSignature=nil
            return
        end
        stopped=false
        local key=signature(state)
        if key~=lastSignature or reason=="world-ready" then
            lastSignature=key;pending=true
        end
        schedule(0.25)
    end
    function owner.Install(candidate)
        if evaluator or type(candidate)~="table" or type(candidate.Evaluate)~="function" then return false end
        if not offers.SetProgressionOfferPredicate(function(id)
            return candidate.Evaluate(id,service.GetState(),false,false)
        end) then return false end
        if not service.RegisterListener(changed) then
            offers.SetProgressionOfferPredicate(nil)
            return false
        end
        evaluator=candidate
        changed(service.GetState(),"installed")
        return true
    end
    return owner
end

if QuestieLoader then
    local module=QuestieLoader:CreateModule("NQuestieProgressionRefresh")
    function module.Install(evaluator)
        if not QuestieCompat or not QuestieCompat.Is335 then return false end
        local service=QuestieLoader:ImportModule("NQuestieProgression")
        local offers=QuestieLoader:ImportModule("AvailableQuests")
        local journey=QuestieLoader:ImportModule("QuestieJourney")
        local timer=QuestieCompat.C_Timer
        if type(service.RegisterListener)~="function" or type(service.GetState)~="function"
            or type(offers.SetProgressionOfferPredicate)~="function" or type(offers.RefreshProgressionOffers)~="function"
            or type(journey.RefreshProgressionSuggestions)~="function" or not timer or type(timer.After)~="function" then return false end
        if not module.private.owner then
            module.private.owner=new(service,offers,journey,timer.After,function()
                return Questie.started and not InCombatLockdown()
            end)
        end
        return module.private.owner.Install(evaluator)
    end
end
return new
