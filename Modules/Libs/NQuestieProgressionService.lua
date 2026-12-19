-- Stage 4 isolated state machine. Factory is registered by the development 335 TOC.
-- No chat, timers, SavedVariables, gameplay mutation, or wire protocol here.
-- The future single shared transport/event owner supplies monotonic time,
-- a fresh session token, and validated server-origin response/hint envelopes.
local INTERVAL, TIMEOUT, MAX_AGE = 180, 10, 360
local RETRY = {30,60,180}
local function stage(v) return type(v)=="number" and v>=0 and v<=18 and v==math.floor(v) end
local function nonempty(v) return type(v)=="string" and #v>0 end
local function new(clock,send,wantRewards)
    assert(type(clock)=="function" and type(send)=="function")
    local service={}
    local identity,verified,pending,nextCheck,failures,serial,dirty=nil,nil,nil,nil,0,0,false
    local listeners={}
    local lastSend
    local function earliest(now)
        -- Server limiter uses whole seconds and admits one query per 2s.
        return math.max(now,lastSend and lastSend+2 or now)
    end
    local function snapshot(now)
        if not identity or not verified or now-verified.at>=MAX_AGE then return nil end
        return {raw=verified.raw,effective=verified.effective,limit=verified.limit,
            enabled=verified.enabled,rewardMask=verified.rewardMask,compoundMask=verified.compoundMask,age=now-verified.at,character=identity.character,realm=identity.realm}
    end
    local function publish(reason)
        for i=1,#listeners do pcall(listeners[i],snapshot(clock()),reason) end
    end
    local function expire(now)
        if verified and now-verified.at>=MAX_AGE then
            verified=nil
            publish("expired")
        end
    end
    local function fail(now)
        pending=nil;dirty=false
        failures=failures+1
        nextCheck=now+RETRY[math.min(failures,#RETRY)]
    end
    local function matches(message)
        return identity and type(message)=="table" and message.version==1
            and message.session==identity.session and message.character==identity.character
            and message.realm==identity.realm
    end
    function service.RegisterListener(callback)
        if type(callback)~="function" then return false end
        for i=1,#listeners do if listeners[i]==callback then return true end end
        listeners[#listeners+1]=callback;return true
    end
    function service.GetState() return snapshot(clock()) end
    function service.GetStatus()
        local now=clock()
        return {active=identity~=nil,verified=snapshot(now)~=nil,pending=pending~=nil,
            failures=failures,nextCheck=nextCheck,deadline=pending and pending.deadline or nil}
    end
    function service.Stop()
        local wasActive=identity~=nil
        identity,verified,pending,nextCheck=nil,nil,nil,nil
        failures,dirty=0,false
        if wasActive then publish("stopped") end
    end
    function service.Start(character,realm,session)
        if not nonempty(character) or not nonempty(realm) or not nonempty(session) then return false end
        if identity and identity.character==character and identity.realm==realm and identity.session==session then return false end
        identity={character=character,realm=realm,session=session}
        verified,pending=nil,nil
        failures,dirty=0,false
        lastSend=nil
        nextCheck=clock()
        publish("session")
        return true
    end
    function service.Tick()
        if not identity then return end
        local now=clock()
        expire(now)
        if pending and now>=pending.deadline then fail(now) end
        if pending or now<nextCheck then return end
        serial=serial+1
        local request={version=1,character=identity.character,realm=identity.realm,
            session=identity.session,request=serial,rewardEvidence=wantRewards==true or wantRewards=="compound",compoundEvidence=wantRewards=="compound"}
        pending={request=serial,deadline=now+TIMEOUT}
        lastSend=now
        local ok,sent=pcall(send,request)
        if (not ok or sent~=true) and pending and pending.request==serial then fail(now) end
    end
    -- verifiedOrigin is supplied ONLY by a future approved transport boundary;
    -- an addon prefix, name match, or client payload alone cannot establish it.
    function service.Receive(message,verifiedOrigin)
        if verifiedOrigin~=true or not matches(message) or not pending
            or message.request~=pending.request then return false end
        local now=clock()
        expire(now)
        if now>=pending.deadline then fail(now);return false end
        if not stage(message.raw) or not stage(message.effective) or message.effective>message.raw
            or not stage(message.limit) or type(message.enabled)~="boolean" then return false end
        local mask=message.rewardMask
        if wantRewards==true or wantRewards=="compound" then
            if type(mask)~="number" or mask<0 or mask>262143 or mask~=math.floor(mask) then return false end
        elseif mask~=nil then return false end
        local compound=message.compoundMask
        if wantRewards=="compound" then
            if type(compound)~="number" or compound<0 or compound>3 or compound~=math.floor(compound) then return false end
        elseif compound~=nil then return false end
        pending=nil
        if dirty then
            -- A hint during a pending query may postdate its snapshot. Query
            -- again instead of publishing that potentially obsolete answer.
            dirty=false;nextCheck=earliest(now);return false
        end
        local changed=not verified or verified.raw~=message.raw or verified.effective~=message.effective
            or verified.limit~=message.limit or verified.enabled~=message.enabled or verified.rewardMask~=mask or verified.compoundMask~=compound
        verified={raw=message.raw,effective=message.effective,limit=message.limit,enabled=message.enabled,rewardMask=mask,compoundMask=compound,at=now}
        failures=0;nextCheck=now+INTERVAL
        if changed then publish("verified") end
        return true
    end
    -- Push is only a prompt to reverify, never an authoritative stage value.
    function service.Hint(message,verifiedOrigin)
        if verifiedOrigin~=true or not matches(message) then return false end
        -- A known change invalidates the old snapshot immediately. Never publish
        -- the hint as a stage, and do not violate the server query rate limit.
        if verified then verified=nil;publish("hint") end
        if pending then dirty=true else nextCheck=earliest(clock()) end
        return true
    end
    return service
end
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionServiceFactory").New=new end
return new
