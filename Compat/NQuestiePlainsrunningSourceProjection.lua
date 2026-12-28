-- Reviewed player-facing source definitions from the public Plainsrunning
-- migration, not from a private database dump. The physical Elder marker
-- must be supplied from verified local evidence; no default or guessed point.
-- Not loaded by the runtime TOC.
local function Project(elderPoint)
    if type(elderPoint)~="table" or elderPoint.verified~=true or elderPoint.areaId~=215
        or elderPoint.uiMapId~=1412 or elderPoint.physicalMap~=1 then return nil,"Elder marker unverified" end
    local function percent(v) return type(v)=="number" and v==v and v>=0 and v<=100 end
    if not percent(elderPoint.x) or not percent(elderPoint.y) then return nil,"invalid Elder marker" end
    return {
        npcs={
            [91000]={name="Elder Stonehoof",minLevel=60,maxLevel=60,rank=0,npcFlags=3,
                zoneID=215,spawns={[215]={{elderPoint.x,elderPoint.y}}}},
        },
        items={
            [91000]={name="Spiritroot",class=12,subClass=0,npcDrops={7726,5254}},
            [91001]={name="Seer's Bark",class=12,subClass=0,npcDrops={780,670}},
            [91002]={name="Glasshide Scales",class=12,subClass=0,npcDrops={5419,5420,5421}},
        },
    }
end
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").ProjectSources=Project
end
return Project
