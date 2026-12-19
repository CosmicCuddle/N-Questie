-- Isolated codec for approved NQIP1 IP-module adapter; registered by the development 335 TOC.
-- No WoW API calls. Transport driver must bind realm/character/session at
-- world ready and invalidate on change. Exact self sender is a necessary
-- check, not cryptographic authentication of a locally modified client.
local Wire={Prefix="NQIP1"}
local function token(v)
    return type(v)=="string" and #v==24 and v:match("^[0-9a-f]+$")~=nil
end
local function request(v)
    return type(v)=="number" and v>=1 and v<=2147483647 and v==math.floor(v)
end
local function stage(v)
    if type(v)~="string" or not v:match("^%d%d?$") or (#v>1 and v:sub(1,1)=="0") then return nil end
    local n=tonumber(v)
    if n and n<=18 then return n end
end
local function name(v)
    return type(v)=="string" and #v>=1 and #v<=48 and not v:find("[%z\1-\31\127]")
end
function Wire.Encode(q)
    if type(q)~="table" or q.version~=1 or not token(q.session) or not request(q.request)
        or not name(q.character) or type(q.realm)~="string" or q.realm=="" then return nil end
    return Wire.Prefix, (q.compoundEvidence==true and "Q3\t" or (q.rewardEvidence==true and "Q2\t" or "Q\t"))..q.session.."\t"..string.format("%.0f",q.request)
end
-- The client realm is a session binding, never a server-asserted string.
-- Require an unchanged local identity and exact server-reported name.
function Wire.Decode(prefix,body,distribution,sender,binding,character,realm)
    if prefix~=Wire.Prefix or distribution~="WHISPER" or type(binding)~="table"
        or not name(character) or character~=binding.character or realm~=binding.realm
        or type(realm)~="string" or realm=="" or sender~=character
        or not token(binding.session) or type(body)~="string" or #body>160 then return nil end
    local ht,hn=body:match("^H\t([0-9a-f]+)\t([^\t]+)$")
    if ht then
        if ht~=binding.session or hn~=character or not name(hn) then return nil end
        return {version=1,session=ht,character=character,realm=realm,hint=true}
    end
    local protocol,t,id,reported,raw,effective,limit,enabled,mask=
        body:match("^R([23])\t([0-9a-f]+)\t(%d+)\t([^\t]+)\t(%d+)\t(%d+)\t(%d+)\t([01])\t(%d+)$")
    local compound
    if t then
        if #mask>(protocol=="3" and 7 or 6) or (#mask>1 and mask:sub(1,1)=="0") then return nil end
        mask=tonumber(mask)
        if not mask or mask>(protocol=="3" and 1048575 or 262143) then return nil end
        if protocol=="3" then
            compound=math.floor(mask/262144)
            mask=mask%262144
        end
    else
        t,id,reported,raw,effective,limit,enabled=
            body:match("^R\t([0-9a-f]+)\t(%d+)\t([^\t]+)\t(%d+)\t(%d+)\t(%d+)\t([01])$")
    end
    if not t or t~=binding.session or reported~=character or not name(reported)
        or #id>10 or id:sub(1,1)=="0" then return nil end
    id=tonumber(id)
    raw,effective,limit=stage(raw),stage(effective),stage(limit)
    if not request(id) or raw==nil or effective==nil or limit==nil or effective>raw then return nil end
    return {version=1,session=t,request=id,character=character,realm=realm,
        raw=raw,effective=effective,limit=limit,enabled=enabled=="1",rewardMask=mask,compoundMask=compound}
end
if QuestieLoader then QuestieLoader:CreateModule("NQuestieProgressionWireFactory").Codec=Wire end
return Wire
