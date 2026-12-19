-- 335-only shared runtime entry point; no Companion or SavedVariables dependency.
-- Loaded before initial world entry; activation occurs after main modules.
local module=QuestieLoader:CreateModule("NQuestieProgression")
if module.private.initialized then return end
module.private.initialized=true
module.version=1
local public
function module.GetState() return public and public.GetState() or nil end
function module.RegisterListener(callback)
    return public and public.RegisterListener(callback) or false
end
if not QuestieCompat or not QuestieCompat.Is335 then return end
local api={CreateFrame=CreateFrame,UnitName=UnitName,GetRealmName=GetRealmName,
    GetTime=GetTime,time=time,random=math.random,SendAddonMessage=SendAddonMessage}
for _,name in ipairs({"CreateFrame","UnitName","GetRealmName","GetTime","time","random","SendAddonMessage"}) do
    if type(api[name])~="function" then return end
end
local new=QuestieLoader:ImportModule("NQuestieProgressionServiceFactory").New
local wire=QuestieLoader:ImportModule("NQuestieProgressionWireFactory").Codec
local install=QuestieLoader:ImportModule("NQuestieProgressionEventsFactory").Install
if type(new)~="function" or type(wire)~="table" or type(install)~="function" then return end
-- Paired development candidate requests exact progression plus AV reward
-- evidence. Q/R and Q2/R2 factories remain supported; an older server
-- cannot verify Q3 and therefore leaves ordinary Questie filters intact.
public=install(module.private,api,new,wire,"compound")
