"""CI-only full staged compile: invented quests, trusted repository baseline.
Never run private or arbitrary supplied Lua. Never publish a staged addon.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from quest_manager_package import ROOTS, REQUIRED
from quest_manager_effective_titles import read_index
from quest_manager_ordinary import generate
from quest_manager_editor import Drafts
from test_quest_manager_ordinary import fixture

IDS=(920301,920302,920303)
STARTERS=(197,823,2229)

def fixtures():
    rows=[fixture(q,k) for q,k in zip(IDS,("npc","item","gameobject"))]
    # Existing public client entity IDs; all source observations here are
    # synthetic, and MUST NOT be mistaken for verified live source evidence.
    for row,starter,zone in zip(rows,STARTERS,(9,9,267)):
        row["source"]["QuestSortID"]=zone
        row["source"]["AllowableRaces"]=1101 if starter!=2229 else 690
        row["relationships"]={"starts":[{"type":"npc","id":starter}],"ends":[{"type":"npc","id":starter}]}
        row["dependencies"]=[]
        def dep(kind,eid):
            if not any(d["type"]==kind and d["id"]==eid for d in row["dependencies"]):
                row["dependencies"].append({"type":kind,"id":eid,"template":{"entry":eid},"spawns":[{"raw":{"guid":eid}}] if kind!="item" else []})
        dep("npc",starter)
        for key in ("RequiredNpcOrGo1","RequiredNpcOrGo2","RequiredNpcOrGoCount1","RequiredNpcOrGoCount2","RequiredItemId1","RequiredItemCount1"):
            row["source"][key]=0
        if row["id"]==IDS[0]:
            row["source"].update(RequiredNpcOrGo1=6,RequiredNpcOrGoCount1=3,RequiredNpcOrGo2=257,RequiredNpcOrGoCount2=2)
            dep("npc",6);dep("npc",257)
        elif row["id"]==IDS[1]:
            row["source"].update(RequiredItemId1=182,RequiredItemCount1=1)
            row["lootEvidence"]=[{"item":182,"candidates":[{"owner":{"type":"npc","id":6}}]}]
            dep("item",182);dep("npc",6)
        else:
            row["source"].update(RequiredNpcOrGo1=-1721,RequiredNpcOrGoCount1=1,RequiredNpcOrGo2=-1722,RequiredNpcOrGoCount2=1)
            dep("gameobject",1721);dep("gameobject",1722)
    return rows

def hidden_absent(path):
    text=Path(path).read_text(encoding="utf-8")
    ids=set();count=None;done=False
    for line in text.splitlines():
        match=re.search(r"NQ_STAGE3_INDEX static_hidden_absent count=([0-9]+) ranges=([0-9]+)$",line)
        if match:
            assert count is None
            count=int(match[1]);assert count<=50000
        match=re.search(r"NQ_STAGE3_RANGES static_hidden_absent (.+)$",line)
        if match:
            assert count is not None and not done
            for value in match[1].split(","):
                a,*b=map(int,value.split("-"));end=b[0] if b else a
                assert 1<=a<=end<=16777215 and end-a+1<=50000
                for qid in range(a,end+1):
                    assert qid not in ids and len(ids)<count;ids.add(qid)
        if line.endswith("NQ_STAGE3_END static_hidden_absent"):
            assert not done and count==len(ids);done=True
    assert done
    return ids

def replace_once(text,old,new):
    assert text.count(old)==1, "Staging harness anchor changed"
    return text.replace(old,new)

def main(log):
    log=Path(log).resolve()
    names,hidden,_,structure=read_index(log,structure=True)
    absent=hidden_absent(log)
    assert not (set(IDS)&(set(names)|hidden|absent))
    rows=fixtures()
    lua,report=generate(rows,Drafts(),log)
    assert not report["generationApproved"]
    repo=Path.cwd()
    data=Path("Compat/NQuestieCustomQuestData.lua")
    validator=Path("cli/validate-335.lua")
    original_data=(repo/data).read_bytes()
    original_validator=(repo/validator).read_bytes()
    with tempfile.TemporaryDirectory(prefix="nq-stage-compile-") as directory:
        root=Path(directory)
        for name in REQUIRED: shutil.copy2(repo/name,root/name)
        for name in ROOTS|{"cli","tools"}: shutil.copytree(repo/name,root/name)
        # Only this disposable copy loads the generated data. Do not replace
        # existing custom rows; check every collision before appending any.
        addition=chr(10).join(["","-- CI-only synthetic additions; never distribute.",
            "do","    local candidates = (function()",lua,"    end)()",
            "    local custom = assert(NQuestieCustomQuestData)",
            "    assert(type(custom.revision)=='number' and type(custom.quests)=='table')",
            "    for id in pairs(candidates) do assert(custom.quests[id]==nil, 'custom collision') end",
            "    for id,row in pairs(candidates) do custom.quests[id]=row end",
            "    custom.revision = custom.revision + 1","end",""])
        (root/data).write_bytes(original_data+addition.encode("ascii"))
        # Narrow, explicit synthetic-only allow-list in the copied validator.
        # Original M0 harness and normal CI expectations remain unchanged.
        script=original_validator.decode("utf-8")
        marker="local failures, passes = {}, 0"
        rules=chr(10).join([f"assert(ALLOWED.questData[{q}]==nil); ALLOWED.questData[{q}]='*'" for q in IDS]+
                           [f"assert(ALLOWED.npcData[{n}]==nil); ALLOWED.npcData[{n}]={{[10]=true,[11]=true}}" for n in STARTERS])
        script=replace_once(script,marker,rules+chr(10)+marker)
        # Validate absence at the inherited stage, not just selected M0 log.
        anchor="    local t0 = os.clock()"
        checks=chr(10).join([f"    assert(QuestieDB.questData[{q}]==nil, 'fixture inherited collision')" for q in IDS])
        script=replace_once(script,anchor,checks+chr(10)+anchor)
        # Independent reverse relation check after real binary compilation.
        anchor="        check(Q(1203, \"questLevel\") == 35 and Q(1203, \"requiredLevel\") == 30, \"compiled 1203 levels 30/35\")"
        checks=chr(10).join([f"        for _,field in ipairs({{'questStarts','questEnds'}}) do local found=false; for _,id in ipairs(QuestieDB.QueryNPCSingle({n},field) or {{}}) do if id=={q} then found=true end end; check(found, 'staged reverse relation {q} '..field) end" for q,n in zip(IDS,STARTERS)])
        script=replace_once(script,anchor,checks+chr(10)+anchor)
        (root/validator).write_text(script,encoding="utf-8")
        out=root/"compiled.log"
        env={k:v for k,v in os.environ.items() if not k.startswith("NQ_")}
        env.update(NQ_VALIDATE_EXPECT_LEVEL_COUNT="58",NQ_STAGE3_PUBLIC_INDEX="1")
        with out.open("wb") as stream:
            result=subprocess.run(["lua","cli/validate-335.lua"],cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=180)
        if result.returncode:
            print(out.read_text(encoding="utf-8",errors="replace")[-12000:])
            raise AssertionError("Full staged compilation failed")
        new_names,new_hidden,_,new_structure=read_index(out,structure=True)
        assert set(new_names)==set(names)|set(IDS)
        assert new_hidden==hidden and hidden_absent(out)==absent
        assert all(new_names[q]==name and new_structure[q]==structure[q] for q,name in names.items())
        assert new_structure[IDS[0]][2]=="6,257"
        assert new_structure[IDS[1]][4]=="182"
        assert new_structure[IDS[2]][3]=="1721,1722"
        for q,n in zip(IDS,STARTERS):
            assert new_structure[q][0]==f"{n}/-/-" and new_structure[q][1]==f"{n}/-/-"
        assert (repo/data).read_bytes()==original_data and (repo/validator).read_bytes()==original_validator
        print(f"NQ_MANAGER_FULL_STAGED_COMPILE_PASS existing={len(names)} added=3 hidden={len(hidden)} hiddenAbsent={len(absent)}")

if __name__=="__main__":
    main(sys.argv[1])
