-- Owner-approved exact restored-only offer gates. 335 development TOC only.
local source="https://github.com/CosmicCuddle/mod-individual-progression/blob/3246f8e078888eddea06bdb0c246b26cb436ca23/data/sql/world/base/zone_silvermoon.sql#L120-L127"
local rows={
    {quest=109681,kind="not-rewarded",rewardQuest=66012,reviewed=true,source=source},
    {quest=109684,kind="not-rewarded",rewardQuest=66012,reviewed=true,source=source}
}
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionRestoredBloodKnight").Rows=rows end
return rows
