-- Owner-approved isolated two exact AND conditions in ElseGroup 1.
-- Development 335 only; no gameplay or server data changes.
local source="https://github.com/CosmicCuddle/mod-individual-progression/blob/3246f8e078888eddea06bdb0c246b26cb436ca23/data/sql/world/base/av.sql#L2441-L2444"
local rows={
    {quest=8271,kind="av-compound",rewardQuest=66005,excludeQuest=7202,reviewed=true,source=source},
    {quest=8272,kind="av-compound",rewardQuest=66005,excludeQuest=7181,reviewed=true,source=source}
}
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionCompoundAV").Rows=rows end
return rows
