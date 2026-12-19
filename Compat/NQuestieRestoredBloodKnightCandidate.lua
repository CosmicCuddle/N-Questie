-- Owner-approved isolated development, NOT activation. No TOC registration.
-- IP3246f8e zone_silvermoon.sql and selected owner metadata. All requested
-- objective slots and actual configured item-use target reconciled.
-- Native spell delivery and marker behaviour remain unverified.
local source="https://github.com/CosmicCuddle/mod-individual-progression/blob/3246f8e078888eddea06bdb0c246b26cb436ca23/data/sql/world/base/zone_silvermoon.sql#L120-L127"
local data={
    quests={
        [109681]={name="A Study in Power",requiredLevel=12,questLevel=-1,zoneOrSort=-141,
            requiredRaces=512,requiredClasses=2,questFlags=136,specialFlags=0,
            preQuestSingle={9678},startedByNpcs={17717},finishedByNpcs={17718},noDirectObjectives=true},
        [109684]={name="Claiming the Light",requiredLevel=12,questLevel=-1,zoneOrSort=-141,
            requiredRaces=512,requiredClasses=2,questFlags=128,specialFlags=0,
            preQuestSingle={109681},nextQuestInChain=9685,startedByNpcs={17718},
            finishedByNpcs={17717},sourceItemId=24157,itemObjectives={24156}},
    },
    -- Verified metadata for review only. No global item drop modification.
    itemUse={provided=24157,required=24156,count=1,spell=45351,target=17544,
        laterQuest=9684,restoredQuest=109684},
    rewardRules={
        {quest=109681,kind="not-rewarded",rewardQuest=66012,reviewed=true,source=source},
        {quest=109684,kind="not-rewarded",rewardQuest=66012,reviewed=true,source=source},
    }
}
-- Only actual loader admission of both records allows this proposal.
function data.SuccessorCorrection(admitted,current)
    if type(admitted)~="table" or type(admitted[109681])~="table" or type(admitted[109684])~="table"
        or type(current)~="table" or #current~=2 or current[1]~=9684 or current[2]~=63866 then return nil end
    local count=0
    for _ in pairs(current) do count=count+1 end
    if count~=2 then return nil end
    return {9684,63866,109684}
end
return data
