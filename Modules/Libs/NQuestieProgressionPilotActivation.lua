-- Owner-approved development pilot only. The server adapter remains default OFF.
-- Loaded after all Questie modules; no setting or SavedVariables writes.
if not QuestieCompat or not QuestieCompat.Is335 then return end
local module=QuestieLoader:CreateModule("NQuestieProgressionPilotActivation")
if module.private.installed then return end
local new=QuestieLoader:ImportModule("NQuestieProgressionEligibilityFactory").New
local rows=QuestieLoader:ImportModule("NQuestieProgressionRewardPilot").Rows
local refresh=QuestieLoader:ImportModule("NQuestieProgressionRefresh")
if type(new)~="function" or type(rows)~="table" or #rows~=12 or type(refresh.Install)~="function" then return end
-- Refuse accidental catalogue expansion or changed reward conditions.
local expected={[8320]=66003,[8349]=66003,[9415]=66005,[9416]=66005,
    [9221]=66006,[9222]=66006,[9223]=66006,[9224]=66006,[9225]=66006,[9226]=66006,[9227]=66006,[9228]=66006}
for _,row in ipairs(rows) do
    if type(row)~="table" or row.kind~="rewarded" or expected[row.quest]~=row.rewardQuest then return end
    expected[row.quest]=nil
end
if next(expected) then return end
local evaluator=new(rows)
if evaluator and refresh.Install(evaluator) then module.private.installed=true end
