local manifest=dofile("Compat/NQuestiePlainsrunningSourceManifest.lua")
local policy=dofile("Modules/Libs/NQuestiePlainsrunningPolicy.lua")(manifest)
local count=0
local function equal(a,b) count=count+1;assert(a==b,tostring(a).." ~= "..tostring(b)) end
local function status(id,s) return (policy.Evaluate(id,s)) end
local s={raceMask=32,level=39,accepted={[91000]=false},rewarded={[91000]=false},nativeOffers={},objectiveComplete={}}
equal(status(91100,s),"locked")
for id in pairs(manifest.quests) do s.accepted[id]=false;s.rewarded[id]=false end
equal(status(91100,s),"not-blocked")
equal(status(91000,s),"not-blocked")
equal(status(91001,s),"locked")
equal(status(91003,s),"locked")
equal(status(1,s),"unknown")
s.raceMask=1;equal(status(91000,s),"locked")
s.raceMask=32;s.level=38;equal(status(91100,s),"locked")
s.level=39;s.accepted[91000]=true;equal(status(91100,s),"locked");equal(status(91000,s),"protected")
s.accepted[91000]=false;s.rewarded[91000]=true
equal(status(91001,s),"not-blocked");equal(status(91100,s),"locked")
s.rewarded[91001]=true;equal(status(91002,s),"not-blocked")
s.rewarded[91002]=true;equal(status(91003,s),"locked")
s.level=40;equal(status(91003,s),"not-blocked")
s.accepted[91003]=true
s.activeOrComplete={[91003]=true}
for _,id in ipairs({91004,91005,91006}) do equal(status(id,s),"locked") end
s.nativeOffers[91004]=true;equal(status(91004,s),"not-blocked")
s.activeOrComplete[91003]=false;equal(status(91004,s),"locked")
s.activeOrComplete[91003]=true
equal(status(91005,s),"locked");equal(status(91006,s),"locked")
s.nativeOffers={};equal(status(91004,s),"locked")
s.accepted[91004]=true;equal(status(91004,s),"protected")
s.accepted[91004]=false;s.rewarded[91004]=true
s.accepted[91003]=false;s.rewarded[91003]=true
s.nativeOffers[91005]=true;equal(status(91005,s),"not-blocked")
equal(status(91006,s),"locked")
s.rewarded[91005]=true;equal(status(91007,s),"locked")
s.rewarded[91006]=true;equal(status(91007,s),"not-blocked")
s.rewarded[91007]=true;equal(status(91008,s),"not-blocked")
equal(status(91000,nil),"locked")
s.accepted[91002]=true;s.objectiveComplete[91002]={[1]=false}
equal(policy.InteractionNpc(91002,1,s),91000)
s.objectiveComplete[91002][1]=true;equal(policy.InteractionNpc(91002,1,s),nil)
s.accepted[91003]=true;s.objectiveComplete[91003]={false,false,false}
equal(policy.InteractionNpc(91003,1,s),7875)
equal(policy.InteractionNpc(91003,2,s),11823)
equal(policy.InteractionNpc(91003,3,s),10428)
s.accepted[91007]=true;s.objectiveComplete[91007]={false,false}
equal(policy.InteractionNpc(91007,1,s),5769)
equal(policy.InteractionNpc(91007,2,s),nil)
s.objectiveComplete[91007][1]=true
equal(policy.InteractionNpc(91007,2,s),3057)
s.objectiveComplete[91007][2]=true
equal(policy.InteractionNpc(91007,2,s),nil)
s.accepted[91005]=true;s.objectiveComplete[91005]={false,false}
equal(policy.InteractionNpc(91005,1,s),nil)
s.objectiveComplete[91003]={};equal(policy.InteractionNpc(91003,1,s),nil)
equal(manifest.activationApproved,false)
print("NQ_PLAINSRUNNING_POLICY_PASS checks="..count)
