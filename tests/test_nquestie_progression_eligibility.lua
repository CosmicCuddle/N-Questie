local new=assert(loadfile("Modules/Libs/NQuestieProgressionEligibility.lua"))()
local checks=0
local function check(v,label) assert(v,label);checks=checks+1 end
-- Synthetic IDs: never imported into the actual quest database.
local rows={
    {quest=2000000001,kind="passed",stage=2,reviewed=true,source="synthetic"},
    {quest=2000000002,kind="passed",stage=8,reviewed=true,source="synthetic"},
    {quest=2000000003,kind="passed",stage=13,reviewed=true,source="synthetic"},
    {quest=2000000004,kind="before",stage=3,reviewed=true,source="synthetic"}
}
local e=assert(new(rows))
local function state(raw,eff,cap,enabled,age)
    return {raw=raw,effective=eff,limit=cap,enabled=enabled,age=age or 0}
end
local function eval(i,s,a,c) return e.Evaluate(2000000000+i,s,a,c) end
for _,v in ipairs({0,1,2,3,7,8,11,12,13,18}) do
    local s=state(v,v,0,true)
    for i,threshold in ipairs({2,8,13}) do
        check(eval(i,s)==(v>=threshold and "not-blocked" or "locked"),"stage boundary")
    end
    check(eval(4,s)==(v<3 and "not-blocked" or "locked"),"before boundary")
end
local x,reason=eval(3,state(13,12,0,true))
check(x=="locked" and reason=="future-stage","paid effective differs from raw")
x,reason=eval(2,state(13,13,7,true))
check(x=="locked" and reason=="configured-cap","cap independent")
check(eval(4,state(7,7,2,true))=="locked","before ignores configured cap")
check(eval(1,state(0,0,0,false))=="unknown","disabled is unknown")
check(eval(1,nil)=="unknown","nil is not stage zero")
check(eval(1,state(0,0,0,true,360))=="unknown","expired")
check(eval(1,state(0,0,0,true,359.9))=="locked","fresh")
check(eval(1,state(0,1,0,true))=="unknown","invalid effective")
check(eval(1,state(1.5,1,0,true))=="unknown","invalid raw")
check(eval(1,state(1,1,19,true))=="unknown","invalid cap")
check(eval(1,state(1,1,0,1))=="unknown","invalid enabled")
check(eval(1,state(1,1,0,true,-1))=="unknown","invalid age")
check(eval(2,state(0,0,0,true),true,false)=="protected","accepted overrides IP")
check(eval(2,nil,false,true)=="protected","history retained")
for _,q in ipairs({2001,1207,1208,1209,30041,91000}) do
    check(e.Evaluate(q,state(0,0,0,true))=="unknown","real unclassified quest untouched")
end
rows[1].stage=18
check(eval(1,state(2,2,0,true))=="not-blocked","copied rules")
check(not new({rows[1],rows[1]}),"duplicate")
check(not new({[2]=rows[2]}),"sparse")
check(not new({{quest=1,kind="passed",stage=0,reviewed=true,source="x"}}),"stage zero predicate invalid")
check(not new({{quest=1,kind="passed",stage=2,reviewed=false,source="x"}}),"unreviewed")
check(not new({{quest=1,kind="era",stage=2,reviewed=true,source="x"}}),"unsupported predicate")
check(not new({{quest=1,kind="passed",stage=2,reviewed=true,source=""}}),"missing evidence")
check(assert(new({})).Evaluate(1,state(0,0,0,true))=="unknown","empty catalogue no guess")
print("STAGE4_ELIGIBILITY_PASS checks="..checks)
