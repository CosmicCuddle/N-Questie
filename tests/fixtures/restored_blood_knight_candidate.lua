-- Positive test only, outside the negative fixture glob. Run AFTER the
-- actual normal 335 corrections and BEFORE compilation. Never loaded by TOC.
return function(db,qk,apply,validationTables)
    assert(type(apply)=="function","missing real correction application function")
    local data=assert(loadfile("Compat/NQuestieRestoredBloodKnightCandidate.lua"))()
    local originalData=NQuestieCustomQuestData
    local originalRegister=QuestieCompat.RegisterCorrection
    local callbacks={}
    NQuestieCustomQuestData={quests=data.quests}
    QuestieCompat.RegisterCorrection=function(name,fn) callbacks[name]=fn end
    local ok,err=pcall(assert(loadfile("tests/compat/nq_restored_loader_candidate.lua")))
    QuestieCompat.RegisterCorrection=originalRegister
    NQuestieCustomQuestData=originalData
    assert(ok,err)
    assert(callbacks.questData and callbacks.npcData,"candidate callbacks missing")
    -- Compute both from the unmodified, corrected baseline before applying.
    local rows=callbacks.questData()
    assert(rows[109681] and rows[109684],"restored pair not admitted")
    local npc=callbacks.npcData()
    assert(npc[17717] and npc[17718],"candidate reverse rows missing")
    local successor=db.questData[9685]
    local alt=data.SuccessorCorrection(rows,successor and successor[qk.preQuestSingle])
    assert(alt,"successor baseline changed")
    rows[9685]={[qk.preQuestSingle]=alt}
    apply("questData",rows,db.questKeysReversed,validationTables)
    apply("npcData",npc,db.npcKeysReversed,validationTables)
    assert(db.questData[109681] and db.questData[109684],"candidate application missing")
    print("RESTORED_FIXTURE_APPLIED")
end
