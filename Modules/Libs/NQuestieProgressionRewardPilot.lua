-- Twelve source/selected-DB reconciled condition definitions, approved for isolated activation.
-- Fresh development 335 only. No private export contents or player records.
local base="https://github.com/CosmicCuddle/mod-individual-progression/blob/3246f8e078888eddea06bdb0c246b26cb436ca23/data/sql/world/base/"
local rows={}
for _,group in ipairs({
    {{8320,8349},66003,"zone_silithus.sql#L120-L127"},
    {{9415,9416},66005,"zone_silithus.sql#L120-L127"},
    {{9221,9222,9223,9224,9225,9226,9227,9228},66006,"zone_eastern_plaguelands.sql#L224-L241"}
}) do
    for _,quest in ipairs(group[1]) do
        rows[#rows+1]={quest=quest,kind="rewarded",rewardQuest=group[2],reviewed=true,source=base..group[3]}
    end
end
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionRewardPilot").Rows=rows end
return rows
