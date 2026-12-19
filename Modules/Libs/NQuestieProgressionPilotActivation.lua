-- Owner-approved isolated 12 + 16 + 2 + 2 quest restrictions; server option default OFF.
-- Loaded after all Questie modules; no settings or SavedVariables writes.
if not QuestieCompat or not QuestieCompat.Is335 then return end
local module=QuestieLoader:CreateModule("NQuestieProgressionPilotActivation")
if module.private.installed then return end
local new=QuestieLoader:ImportModule("NQuestieProgressionEligibilityFactory").New
local pilot=QuestieLoader:ImportModule("NQuestieProgressionRewardPilot").Rows
local batch=QuestieLoader:ImportModule("NQuestieProgressionRewardBatch02").Rows
local refresh=QuestieLoader:ImportModule("NQuestieProgressionRefresh")
if type(new)~="function" or type(refresh.Install)~="function" then return end
local rows={}
local function append(source,expected,count)
    if type(source)~="table" or #source~=count then return false end
    local seen=0
    for index,row in pairs(source) do
        if type(index)~="number" or index<1 or index>count or index~=math.floor(index)
            or type(row)~="table" then return false end
        local reward=expected[row.quest]
        if not reward or row.rewardQuest~=math.abs(reward)
            or row.kind~=(reward>0 and "rewarded" or "not-rewarded") then return false end
        expected[row.quest]=nil
        rows[#rows+1]=row
        seen=seen+1
    end
    return seen==count and not next(expected)
end
if not append(pilot,{[8320]=66003,[8349]=66003,[9415]=66005,[9416]=66005,
    [9221]=66006,[9222]=66006,[9223]=66006,[9224]=66006,[9225]=66006,[9226]=66006,
    [9227]=66006,[9228]=66006},12) then return end
-- Keep the original approved pilot if the second batch is missing or malformed.
-- Never partially install a damaged or unapproved batch.
local pilotCount=#rows
if not append(batch,{[11451]=66008,[11481]=66012,[11482]=66012,[9681]=66012,[9684]=66012,
    [9189]=66008,[9425]=66008,[9601]=66008,[7161]=-66008,[7162]=-66008,[7163]=-66008,
    [7164]=-66008,[7165]=-66008,[7166]=-66008,[7181]=-66005,[7202]=-66005},16) then
    for i=#rows,pilotCount+1,-1 do rows[i]=nil end
end
local evaluator=new(rows)
-- Invalid evidence metadata in batch02 must not disable valid original rules.
if not evaluator and #rows>pilotCount then
    for i=#rows,pilotCount+1,-1 do rows[i]=nil end
    evaluator=new(rows)
end
-- Append the two approved compound conditions atomically. A damaged
-- compound catalogue must never disable the previously approved evaluator.
if evaluator and #rows==28 then
    local compound=QuestieLoader:ImportModule("NQuestieProgressionCompoundAV").Rows
    local expected={[8271]=7202,[8272]=7181}
    local count=0
    local valid=type(compound)=="table" and #compound==2
    if valid then
        for index,row in pairs(compound) do
            if type(index)~="number" or index<1 or index>2 or index~=math.floor(index)
                or type(row)~="table" or row.kind~="av-compound" or row.rewardQuest~=66005
                or not expected[row.quest] or expected[row.quest]~=row.excludeQuest then
                valid=false;break
            end
            expected[row.quest]=nil
            rows[#rows+1]=row
            count=count+1
        end
    end
    if valid and count==2 and not next(expected) then
        evaluator=new(rows) or evaluator
    end
end
-- Owner-approved conservative offer policy for restored-only IDs.
-- Keep all previous unknown handling unchanged. Even if a damaged batch
-- prevents the pair from being classified, do not advertise its new offers.
if evaluator then
    local previous=evaluator
    local restored=QuestieLoader:ImportModule("NQuestieProgressionRestoredBloodKnight").Rows
    local pair={}
    if type(restored)=="table" and #restored==2 then
        local expected={[109681]=true,[109684]=true}
        for index,row in pairs(restored) do
            if type(index)~="number" or index<1 or index>2 or index~=math.floor(index)
                or type(row)~="table" or not expected[row.quest]
                or row.kind~="not-rewarded" or row.rewardQuest~=66012 then
                pair={};break
            end
            expected[row.quest]=nil;pair[#pair+1]=row
        end
    end
    local restoredEvaluator=#pair==2 and new(pair) or nil
    evaluator={Evaluate=function(id,state,accepted,completed)
        if id~=109681 and id~=109684 then return previous.Evaluate(id,state,accepted,completed) end
        if accepted or completed then return "protected","restored-history" end
        if not restoredEvaluator then return "locked","restored-rules-unavailable" end
        local result,reason=restoredEvaluator.Evaluate(id,state,false,false)
        if result=="unknown" then return "locked","restored-evidence-unavailable" end
        return result,reason
    end}
end
if evaluator and refresh.Install(evaluator) then module.private.installed=true end
