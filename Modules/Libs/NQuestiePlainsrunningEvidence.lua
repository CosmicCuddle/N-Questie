-- 3.3.5a read-only evidence adapter for the Plainsrunning policy.
-- Deliberately dormant until the reviewed runtime integration is installed.
-- No SavedVariables, selection changes, gossip actions, or invented offer IDs.
local function New(api,manifest)
    local owner={}
    local identity,rewarded
    local function guid()
        local value=api.UnitGUID("player")
        return type(value)=="string" and value~="" and value or nil
    end
    function owner.Reset()
        identity=nil;rewarded=nil
    end
    function owner.BeginSession()
        owner.Reset()
        identity=guid()
        return identity~=nil
    end
    -- Call only on the native QUEST_QUERY_COMPLETE event, after a request
    -- belonging to this session. Use a fresh table, not Questie's saved history.
    function owner.OnRewardQueryComplete()
        rewarded=nil
        if not identity or guid()~=identity or type(api.GetQuestsCompleted)~="function" then return false end
        local result={}
        local ok=pcall(api.GetQuestsCompleted,result)
        if not ok or guid()~=identity then return false end
        local snapshot={}
        for id in pairs(manifest.quests) do
            local value=result[id]
            if value~=nil and value~=false and value~=true and value~=1 then return false end
            snapshot[id]=value==true or value==1
        end
        rewarded=snapshot
        return true
    end
    -- Reward status can change between queries. Invalidate on a native
    -- turn-in, then wait for a new QUEST_QUERY_COMPLETE before promoting offers.
    function owner.InvalidateRewards()
        rewarded=nil
    end
    function owner.Read()
        if not identity or guid()~=identity then owner.Reset();return nil end
        local _,race=api.UnitRace("player")
        local level=api.UnitLevel("player")
        local s={raceMask=race=="Tauren" and 32 or nil,level=level,
            accepted={},activeOrComplete={},rewarded={},objectiveComplete={},nativeOffers={}}
        if rewarded then for id,value in pairs(rewarded) do s.rewarded[id]=value end end
        local entries,total=api.GetNumQuestLogEntries()
        if type(entries)~="number" or entries~=math.floor(entries) or entries<0 or entries>75
            or type(total)~="number" or total~=math.floor(total) or total<0 or total>entries then return nil end
        local seen,number={},0
        for i=1,entries do
            -- Native 3.3.5a signature: ID ninth, header fifth, status seventh.
            local title,_,_,_,header,_,complete,_,id=api.GetQuestLogTitle(i)
            if type(title)~="string" or title=="" or
                (header~=nil and header~=false and header~=true and header~=0 and header~=1) then return nil end
            if header~=true and header~=1 then
                if type(id)~="number" or id<1 or id~=math.floor(id) or seen[id] then return nil end
                seen[id]=true;number=number+1
                if manifest.quests[id] then
                    s.accepted[id]=true
                    if complete==nil or complete==0 or complete==1 then s.activeOrComplete[id]=true
                    elseif complete==-1 then s.activeOrComplete[id]=false end
                    local q=manifest.quests[id]
                    local count=api.GetNumQuestLeaderBoards(i)
                    if count==#q.objectives then
                        local states={}
                        for index=1,count do
                            local o=q.objectives[index]
                            if o.kind=="scriptedCredit" then
                                local desc,kind,done=api.GetQuestLogLeaderBoard(index,i)
                                -- No title/description matching or fabricated credit.
                                -- Whole quest completion is trusted only if the server
                                -- reports it; otherwise use explicit native objective flags.
                                if type(desc)=="string" and desc~="" and (kind=="monster" or kind=="event" or kind=="killcredit") then
                                    if complete==1 then states[index]=true
                                    elseif done==true or done==1 then states[index]=true
                                    elseif done==false or done==0 then states[index]=false end
                                end
                            end
                        end
                        s.objectiveComplete[id]=states
                    end
                end
            end
        end
        -- Collapsed/missing or inconsistent log rows cannot prove absence.
        if number~=total or guid()~=identity then return nil end
        for id in pairs(manifest.quests) do
            if not seen[id] then s.accepted[id]=false;s.activeOrComplete[id]=false end
        end
        -- Legacy gossip returns titles, not exact IDs. Leave nativeOffers
        -- empty until an independently reviewed exact-ID evidence path exists.
        return s
    end
    return owner
end
if QuestieCompat and QuestieCompat.Is335 and QuestieLoader and type(QuestieLoader.CreateModule)=="function" then
    QuestieLoader:CreateModule("NQuestiePlainsrunning").NewEvidence=New
end
return New
