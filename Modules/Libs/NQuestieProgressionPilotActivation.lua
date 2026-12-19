-- Owner-approved isolated 12 + 16 quest restrictions; server option default OFF.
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
if evaluator and refresh.Install(evaluator) then module.private.installed=true end
