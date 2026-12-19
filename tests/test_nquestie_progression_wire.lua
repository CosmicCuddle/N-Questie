local Wire=assert(loadfile("Modules/Libs/NQuestieProgressionWire.lua"))()
local new=assert(loadfile("Modules/Libs/NQuestieProgressionService.lua"))()
local checks=0
local function check(v,label) assert(v,label);checks=checks+1 end
local token="0123456789abcdef01234567"
local binding={character="Test",realm="Realm",session=token}
local q={version=1,character="Test",realm="Realm",session=token,request=1}
local prefix,body=Wire.Encode(q)
check(prefix=="NQIP1" and body=="Q\t"..token.."\t1","shared wire fixture")
local function reply(id,raw,eff,limit,enabled)
    return "R\t"..token.."\t"..id.."\tTest\t"..raw.."\t"..eff.."\t"..limit.."\t"..enabled
end
local function decode(b,p,d,s,c,r,bind)
    return Wire.Decode(p or prefix,b,d or "WHISPER",s or "Test",bind or binding,c or "Test",r or "Realm")
end
local m=decode(reply(1,0,0,0,1))
check(m and m.raw==0 and m.effective==0 and m.limit==0 and m.enabled==true,"shared zero fixture")
m=decode(reply(1,13,12,7,0))
check(m and m.raw==13 and m.effective==12 and m.limit==7 and not m.enabled,"shared paid/cap fixture")
check(decode(reply(2147483647,18,18,0,1)).request==2147483647,"max request")
for _,b in ipairs({reply(0,0,0,0,1),reply("01",0,0,0,1),reply(2147483648,0,0,0,1),
    reply("1.0",0,0,0,1),reply(1,19,0,0,1),reply(1,2,3,0,1),reply(1,2,2,19,1),
    reply(1,"00",0,0,1),reply(1,0,0,0,2),reply(1,0,0,0,1).."\t",
    reply(1,0,0,0,1):gsub("Test","Other"),reply(1,0,0,0,1):gsub(token,string.rep("a",24)),
    string.rep("X",161),"Q\t"..token.."\t1","R\t"..token}) do
    check(not decode(b),"reject malformed body")
end
local valid=reply(1,0,0,0,1)
check(not decode(valid,"NQIP10"),"prefix")
check(not decode(valid,nil,"GUILD"),"distribution")
check(not decode(valid,nil,nil,"Other"),"sender")
check(not decode(valid,nil,nil,nil,"Other"),"character")
check(not decode(valid,nil,nil,nil,nil,"Other"),"realm")
for _,n in ipairs({0,-1,1.5,2147483648,math.huge}) do q.request=n;check(not Wire.Encode(q),"invalid outgoing request") end
q.request=1;q.session="invalid";check(not Wire.Encode(q),"invalid token")
local now,sent=0,{}
local service=new(function() return now end,function(req)
    local p,b=Wire.Encode(req)
    sent[#sent+1]={p,b}
    return p~=nil
end)
check(service.Start(binding.character,binding.realm,binding.session),"start")
service.Tick()
check(#sent==1 and sent[1][2]=="Q\t"..token.."\t1","encoded real request")
check(service.Receive(decode(valid),true) and service.GetState().raw==0,"decoded actual state")
now=180;service.Tick()
check(#sent==2 and sent[2][2]=="Q\t"..token.."\t2","second correlated poll")
check(not service.Receive(decode(valid),true),"old valid wire rejected by service")
check(service.Receive(decode(reply(2,13,12,7,1)),true) and service.GetState().effective==12,"fresh response accepted")
service.Stop()
check(not service.Receive(decode(reply(2,13,12,7,1)),true) and not service.GetState(),"logout invalidates")
print("STAGE4_WIRE_PASS checks="..checks)
