-- Isolated projection into the existing guarded Questie custom record format.
-- The source manifest and this projection are not loaded by the runtime TOC.
-- Scripted credits use the dedicated candidate-loader field; never killNpcs.
local function Project(manifest)
    assert(manifest.activationApproved==false and manifest.sourceRevision=="bf92bf0aa4caefb7ce0e43514151386043ffcd2c")
    local function copy(list)
        local out={}
        for i,value in ipairs(list or {}) do out[i]=value end
        return out
    end
    local quests={}
    for id,q in pairs(manifest.quests) do
        local record={name=q.name,requiredLevel=q.minLevel,questLevel=q.questLevel,
            zoneOrSort=-1011,requiredRaces=32,requiredClasses=0,
            questFlags=256,specialFlags=0,startedByNpcs=copy(q.starts),finishedByNpcs=copy(q.ends)}
        -- Server SpecialFlags 320 = no rep spillover + no Loremaster count;
        -- neither represents a repeatable or event flag in Questie's schema.
        if #q.objectives==0 then record.noDirectObjectives=true end
        for _,o in ipairs(q.objectives) do
            if o.kind=="kill" then
                record.killNpcs=record.killNpcs or {}
                record.killNpcs[#record.killNpcs+1]=o.id
            elseif o.kind=="item" then
                record.itemObjectives=record.itemObjectives or {}
                record.itemObjectives[#record.itemObjectives+1]=o.id
            elseif o.kind=="scriptedCredit" then
                record.scriptedCredits=record.scriptedCredits or {}
                record.scriptedCredits[#record.scriptedCredits+1]={o.id,o.interactionNpc}
            else error("Unsupported Plainsrunning objective kind") end
        end
        -- Questie preQuestSingle is an OR list; preQuestGroup is an AND
        -- list (with inherited exclusive-group alternatives). The separate
        -- exact reward policy still checks all four actual rewards.
        if q.rewardedAll and #q.rewardedAll==1 then record.preQuestSingle=copy(q.rewardedAll)
        elseif q.rewardedAll then record.preQuestGroup=copy(q.rewardedAll) end
        -- Suppress optional breadcrumb after target accepted/rewarded;
        -- do not add a mandatory prerequisite to 91000.
        if q.optionalBreadcrumbFor then record.nextQuestInChain=q.optionalBreadcrumbFor end
        -- Regional trial (active OR rewarded parent) and condition 107
        -- deliberately remain in the runtime policy, not parentQuest.
        quests[id]=record
    end
    return quests
end
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").ProjectQuests=Project
end
return Project
