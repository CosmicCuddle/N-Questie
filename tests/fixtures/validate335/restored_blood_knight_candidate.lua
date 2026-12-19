-- Positive fixture, never loaded in the actual addon. Exercise the real
-- correction registry and compiler without replacing the reviewed active loader.
return function(ctx)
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
    assert(callbacks.questData and callbacks.npcData)
    ctx.registerNQuestie("questData",function()
        local rows=callbacks.questData()
        assert(rows[109681] and rows[109684],"restored pair not admitted")
        local successor=ctx.QuestieDB.questData[9685]
        local alt=data.SuccessorCorrection(rows,successor and successor[ctx.QK.preQuestSingle])
        assert(alt,"successor baseline changed")
        rows[9685]={[ctx.QK.preQuestSingle]=alt}
        return rows
    end)
    ctx.registerNQuestie("npcData",callbacks.npcData)
end
