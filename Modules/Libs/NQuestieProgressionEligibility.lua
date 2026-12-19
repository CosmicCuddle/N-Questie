-- Display-only eligibility evaluator for the approved development pilot.
-- An explicit reviewed record is required; no zone/level/title inference.
-- "not-blocked" means this IP predicate passed, not server CanTakeQuest.
local function stage(v)
    return type(v)=="number" and v>=0 and v<=18 and v==math.floor(v)
end
local function id(v)
    return type(v)=="number" and v>=1 and v<=2147483647 and v==math.floor(v)
end
local function validState(s)
    return type(s)=="table" and stage(s.raw) and stage(s.effective) and s.effective<=s.raw
        and stage(s.limit) and type(s.enabled)=="boolean"
        and type(s.age)=="number" and s.age>=0 and s.age<360
end
local function validRule(r)
    return type(r)=="table" and r.reviewed==true and type(r.source)=="string" and #r.source>0
        and (((r.kind=="passed" or r.kind=="before") and stage(r.stage) and r.stage>0)
            or ((r.kind=="rewarded" or r.kind=="not-rewarded") and id(r.rewardQuest) and r.rewardQuest>=66001 and r.rewardQuest<=66018)
            or (r.kind=="av-compound" and r.rewardQuest==66005 and ((r.quest==8271 and r.excludeQuest==7202)
                or (r.quest==8272 and r.excludeQuest==7181))))
end
local function new(rows)
    -- Validate the entire batch before use; duplicate IDs or ambiguous data
    -- must not silently replace a reviewed rule.
    local rules={}
    if type(rows)~="table" then return nil,"invalid catalogue" end
    local count=0
    for k,r in pairs(rows) do
        if not id(k) or type(r)~="table" or not id(r.quest) or not validRule(r)
            or rules[r.quest] then return nil,"invalid or duplicate rule" end
        count=count+1
        rules[r.quest]={kind=r.kind,stage=r.stage,rewardQuest=r.rewardQuest,excludeQuest=r.excludeQuest,source=r.source}
    end
    if count~=#rows then return nil,"sparse catalogue" end
    for i=1,count do if not rows[i] then return nil,"sparse catalogue" end end
    local evaluator={}
    function evaluator.Evaluate(quest,state,accepted,completed)
        -- Caller uses this only for available offers / suggestions; never
        -- suppress accepted quest objectives, turn-in or historical browsing.
        if accepted then return "protected","accepted" end
        if completed then return "protected","completed" end
        local r=rules[quest]
        if not r then return "unknown","unclassified" end
        if not validState(state) then return "unknown","unverified" end
        if not state.enabled then return "unknown","ip-disabled" end
        -- Pinned IP hasPassedProgression uses enabled, configured limit
        -- and effective stage. isBeforeProgression uses effective only.
        -- Disabled IP is intentionally unknown for display, not a new gate.
        if r.kind=="rewarded" or r.kind=="not-rewarded" or r.kind=="av-compound" then
            local mask=state.rewardMask
            if type(mask)~="number" or mask<0 or mask>262143 or mask~=math.floor(mask) then
                return "unknown","reward-evidence-unavailable"
            end
            local rewarded=math.floor(mask/2^(r.rewardQuest-66001))%2==1
            if r.kind=="av-compound" then
                local av=state.compoundMask
                if type(av)~="number" or av<0 or av>3 or av~=math.floor(av) then
                    return "unknown","compound-evidence-unavailable"
                end
                local excluded=math.floor(av/(r.excludeQuest==7202 and 1 or 2))%2==1
                if not rewarded or excluded then return "locked","compound-reward-condition" end
                return "not-blocked","compound-reward-predicate-passed"
            end
            if r.kind=="rewarded" and not rewarded then
                return "locked","required-reward-missing"
            elseif r.kind=="not-rewarded" and rewarded then
                return "locked","excluded-reward-present"
            end
            return "not-blocked","reward-predicate-passed"
        end
        if r.kind=="passed" then
            if state.limit~=0 and r.stage>state.limit then return "locked","configured-cap" end
            if state.effective<r.stage then return "locked","future-stage" end
        elseif state.effective>=r.stage then
            return "locked","past-stage"
        end
        return "not-blocked","ip-predicate-passed"
    end
    return evaluator
end
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionEligibilityFactory").New=new end
return new
