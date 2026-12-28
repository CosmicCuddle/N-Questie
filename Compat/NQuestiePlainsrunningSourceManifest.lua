-- Plainsrunning server-source manifest. Review candidate, deliberately NOT loaded by the TOC.
-- This is source evidence, not a QuestieDB overlay. Do not register or execute as quest corrections.
-- Authoritative release: Mod-Naxxramas-Core bf92bf0aa4caefb7ce0e43514151386043ffcd2c,
-- data/sql/db-world/2026_12_15_00..07_plr_*.sql; PLR-QChain final handover.
-- No private spawn locations included. Server flags are not yet translated.
local M = {
    sourceRevision = "bf92bf0aa4caefb7ce0e43514151386043ffcd2c",
    requiredRaces = 32,
    requiredClasses = 0,
    questSortID = -1011,
    serverFlags = 256,
    serverSpecialFlags = 320,
    activationApproved = false,
    quests = {
        [91100] = {name="The Path of Our Ancestors", minLevel=39, questLevel=39,
            starts={3690}, ends={3057}, optionalBreadcrumbFor=91000, objectives={}},
        [91000] = {name="A Rite of Passage", minLevel=39, questLevel=39,
            starts={3057}, ends={91000}, objectives={}},
        [91001] = {name="Preparations for the Rite", minLevel=39, questLevel=41,
            starts={91000}, ends={91000}, rewardedAll={91000}, objectives={
                {kind="item",id=8831,count=3}, {kind="item",id=4589,count=7},
                {kind="item",id=91000,count=4}, {kind="item",id=91001,count=12}}},
        [91002] = {name="Shu'halo of Old", minLevel=39, questLevel=41,
            starts={91000}, ends={91000}, rewardedAll={91001}, objectives={
                {kind="scriptedCredit",id=91001,count=1,interactionNpc=91000,
                    completion="serverCeremonyCredit"}}},
        [91003] = {name="Beyond the Plains", minLevel=40, questLevel=41,
            starts={91000}, ends={7875,11823,10428}, rewardedAll={91002}, objectives={
                {kind="scriptedCredit",id=91002,count=1,interactionNpc=7875,rewardQuest=91004},
                {kind="scriptedCredit",id=91003,count=1,interactionNpc=11823,rewardQuest=91005},
                {kind="scriptedCredit",id=91004,count=1,interactionNpc=10428,rewardQuest=91006}}},
        [91004] = {name="A Necessary Cull", minLevel=40, questLevel=42,
            starts={7875}, ends={7875}, dialogueGate={parent=91003,receiptBit=1,conditionType=107}, objectives={
                {kind="kill",id=5286,count=12}}},
        [91005] = {name="The Burden of Our Ancestors", minLevel=40, questLevel=41,
            starts={11823}, ends={11823}, dialogueGate={parent=91003,receiptBit=2,conditionType=107}, objectives={
                {kind="kill",id=4658,count=12}, {kind="kill",id=4659,count=8}}},
        [91006] = {name="Blessings of Tradition", minLevel=40, questLevel=43,
            starts={10428}, ends={10428}, dialogueGate={parent=91003,receiptBit=4,conditionType=107}, objectives={
                {kind="item",id=91002,count=10}}},
        [91007] = {name="The Path of the Earth Mother", minLevel=40, questLevel=43,
            starts={7875,11823,10428}, ends={3057}, rewardedAll={91003,91004,91005,91006}, objectives={
                {kind="scriptedCredit",id=91005,count=1,interactionNpc=5769},
                {kind="scriptedCredit",id=91006,count=1,interactionNpc=3057,requiresObjective=1}}},
        [91008] = {name="A Rite Fulfilled", minLevel=40, questLevel=43,
            starts={3057}, ends={91000}, rewardedAll={91007}, objectives={}},
    },
    -- The virtual credit templates and ceremony summons are not map targets.
    virtualCredits = {91001,91002,91003,91004,91005,91006},
    temporarySummons = {91007,91008,91009},
    customPhysicalNpc = {id=91000,name="Elder Stonehoof",spawnVerified=false},
    -- Preserve existing stock sources for items 8831 and 4589.
    -- These are observed loot template entries, not independently verified
    -- live NPC loot ownership or actual spawn positions.
    customItems = {
        [91000] = {name="Spiritroot",lootEntries={7726,5254},chance=15,minCount=1,maxCount=1,questRequired=true,group=0},
        [91001] = {name="Seer's Bark",lootEntries={780,670},chance=28,minCount=1,maxCount=1,questRequired=true,group=0},
        [91002] = {name="Glasshide Scales",lootEntries={5419,5420,5421},chance=27,minCount=1,maxCount=2,questRequired=true,group=1},
        [91003] = {name="Cracked Glasshide Scales",lootEntries={5419,5420,5421},chance=73,minCount=1,maxCount=2,questRequired=false,group=1,junk=true},
    },
    -- Guidance only: actual native trainer applies its own checks and fee.
    training = {spell=90068,npc=3690,trainer=37,level=40,costCopper=150000,
        requiresKnownRank1=true,rewardedAll={91000,91001,91002,91003,91004,91005,91006,91007,91008}},
}
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").Manifest=M
end
return M
