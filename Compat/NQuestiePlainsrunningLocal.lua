-- Local-only placement file. The repository deliberately contains no
-- owner-private coordinates. A reviewed private test copy may supply:
-- QuestieCompat.NQuestiePlainsrunningLocalPoint = {
--     verified=true, areaId=215, uiMapId=1412, physicalMap=1, x=..., y=...
-- }
-- Do not publish a locally populated copy.
if QuestieCompat and QuestieCompat.Is335 then
    QuestieCompat.NQuestiePlainsrunningLocalPoint=nil
end
