-- Configure the full ten-quest batch only with reviewed local source data.
-- No fallback marker, no partial dataset, no change to the original six quests.
if not QuestieCompat or not QuestieCompat.Is335 then return end
local module=QuestieLoader:ImportModule("NQuestiePlainsrunning")
local custom=NQuestieCustomQuestData
local point=QuestieCompat.NQuestiePlainsrunningLocalPoint
if not point or type(custom)~="table" or type(custom.quests)~="table"
    or type(module.ProjectSources)~="function" or type(module.ProjectQuests)~="function"
    or type(module.Manifest)~="table" then return end
local sources=module.ProjectSources(point)
if not sources then return end
local records=module.ProjectQuests(module.Manifest)
local count=0
for id in pairs(records) do
    if custom.quests[id]~=nil then return end
    count=count+1
end
if count~=10 then return end
for id,record in pairs(records) do custom.quests[id]=record end
custom.plainsrunningSources=sources
QuestieCompat.NQuestiePlainsrunningSourceKey=string.format("plr1:%.8f:%.8f",point.x,point.y)
QuestieCompat.NQuestiePlainsrunningConfigured=true
