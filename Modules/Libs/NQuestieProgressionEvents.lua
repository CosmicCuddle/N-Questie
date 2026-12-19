-- Isolated legacy client event owner. Factory is registered by the development 335 TOC.
-- Caller supplies a single owner table and actual legacy APIs only after native review.
-- No settings, chat commands, quest filters or Companion dependencies.
local function install(owner,api,newService,Wire,wantRewards)
    if owner.progressionEvents then return owner.progressionEvents end
    local binding,world,closed=nil,false,false
    local listeners={}
    local frame=api.CreateFrame("Frame")
    local function identity()
        local c,r=api.UnitName("player"),api.GetRealmName()
        if type(c)=="string" and c~="" and type(r)=="string" and r~="" then return c,r end
    end
    -- No RNG reseeding or SavedVariables. Time + uptime + random suffix,
    -- probabilistic correlation only, not cryptographic authentication.
    local function makeToken()
        return string.format("%08x%08x%04x%04x",api.time()%4294967296,
            math.floor(api.GetTime()*1000)%4294967296,api.random(0,65535),api.random(0,65535))
    end
    local function same(c,r)
        return binding and c==binding.character and r==binding.realm
    end
    local service=newService(api.GetTime,function(q)
        local c,r=identity()
        if not world or closed or not same(c,r) then return false end
        local prefix,body=Wire.Encode(q)
        if not prefix then return false end
        -- Legacy SendAddonMessage returns no value on success.
        local ok,result=pcall(api.SendAddonMessage,prefix,body,"WHISPER",c)
        return ok and result~=false
    end,wantRewards)
    local public={}
    function public.GetState()
        local c,r=identity()
        if closed or not world or not same(c,r) then return nil end
        return service.GetState()
    end
    local function notify(reason)
        for i=1,#listeners do pcall(listeners[i],public.GetState(),reason) end
    end
    function public.RegisterListener(callback)
        if type(callback)~="function" then return false end
        for i=1,#listeners do if listeners[i]==callback then return true end end
        listeners[#listeners+1]=callback
        return true
    end
    service.RegisterListener(function(_,reason) notify(reason) end)
    local function reconcile()
        local c,r=identity()
        if not c then
            if binding then binding=nil;service.Stop() end
            return false
        end
        if not same(c,r) then
            binding={character=c,realm=r,session=makeToken()}
            service.Start(c,r,binding.session)
        end
        return true
    end
    local elapsed=0
    frame:SetScript("OnUpdate",function(_,dt)
        if closed or not world then return end
        elapsed=elapsed+dt
        if elapsed<0.25 then return end
        elapsed=0
        if reconcile() then service.Tick() end
    end)
    frame:SetScript("OnEvent",function(_,event,prefix,body,distribution,sender)
        if closed then return end
        if event=="PLAYER_ENTERING_WORLD" then
            local wasWorld=world
            local oldBinding=binding
            world=true;elapsed=0
            if reconcile() then
                service.Tick()
                if not wasWorld and oldBinding==binding then notify("world-ready") end
            end
        elseif event=="PLAYER_LEAVING_WORLD" then
            if world then world=false;notify("world-leaving") end
        elseif event=="PLAYER_LOGOUT" then
            closed=true;world=false;binding=nil
            service.Stop()
            frame:UnregisterAllEvents()
            frame:SetScript("OnUpdate",nil)
            frame:SetScript("OnEvent",nil)
        elseif event=="CHAT_MSG_ADDON" and world and binding then
            local c,r=identity()
            if not same(c,r) then binding=nil;service.Stop();return end
            local message=Wire.Decode(prefix,body,distribution,sender,binding,c,r)
            -- Reserved prefix interception and native sender shape must be
            -- proved with the approved server adapter before live loading.
            if message then
                if message.hint then service.Hint(message,true) else service.Receive(message,true) end
            end
        end
    end)
    for _,event in ipairs({"PLAYER_ENTERING_WORLD","PLAYER_LEAVING_WORLD","PLAYER_LOGOUT","CHAT_MSG_ADDON"}) do
        frame:RegisterEvent(event)
    end
    owner.progressionEvents=public
    return public
end
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionEventsFactory").Install=install end
return install
