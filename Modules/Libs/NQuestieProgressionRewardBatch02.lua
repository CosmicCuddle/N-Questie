-- Source-backed, selected DB reconciled, owner-approved isolated batch 02.
-- Loaded by development 335 TOC only; preserve original twelve-quest pilot.
-- Excludes static hidden, absent and compound gates.
local base="https://github.com/CosmicCuddle/mod-individual-progression/blob/3246f8e078888eddea06bdb0c246b26cb436ca23/"
local rows={}
for _,group in ipairs({
    {{11451},"rewarded",66008,"data/sql/world/base/zone_stormwind.sql#L310-L314"},
    {{11481,11482},"rewarded",66012,"data/sql/world/base/zone_shattrath.sql#L7-L13"},
    {{9681,9684},"rewarded",66012,"data/sql/world/base/zone_silvermoon.sql#L120-L127"},
    {{9189,9425,9601},"rewarded",66008,"optional/sql/world/zz_optional_phasing.sql#L193-L198"},
    {{7161,7162,7163,7164,7165,7166},"not-rewarded",66008,"data/sql/world/base/av.sql#L2413-L2425"},
    {{7181,7202},"not-rewarded",66005,"data/sql/world/base/av.sql#L2436-L2439"}
}) do
    for _,quest in ipairs(group[1]) do
        rows[#rows+1]={quest=quest,kind=group[2],rewardQuest=group[3],reviewed=true,source=base..group[4]}
    end
end
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionRewardBatch02").Rows=rows end
return rows
