"""Receipt-bound compiler staging using a trusted local development checkout.
Never execute ZIP-supplied Lua, install, release, or approve gameplay.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys
from contextlib import contextmanager
import zipfile
from quest_manager_addon_backup import plain, relative_name, MAX_FILE
from quest_manager_approval import verify_receipt, archive_hash
from quest_manager_backup import publish
from quest_manager_draft_file import _unique
from quest_manager_editor import Drafts
from quest_manager_effective_titles import read_index, MAX_BYTES
from quest_manager_master import load
from quest_manager_ordinary import convert, convert_batch, generate, linked_components
from quest_manager_package import ROOTS, REQUIRED, PREFIX, MANIFEST, hash_bytes, json_bytes, baseline_inventory
from quest_manager_review import ReviewError
import quest_manager_test_bundle as test_bundle
import quest_manager_source_audit as source_audit
import quest_manager_marker_stage as marker_stage
import quest_manager_object_provision as object_provision
import quest_manager_npc_item_provision as npc_item_provision

DATA=Path("Compat/NQuestieCustomQuestData.lua")
CORRECTION=Path("Compat/NQuestieExistingQuestCorrections.lua")
VALIDATOR=Path("cli/validate-335.lua")
SUFFIX=".nqcompile.json"

def replace_once(text,old,new):
    if text.count(old)!=1: raise ReviewError("Staging harness anchor changed.")
    return text.replace(old,new)

def sha_file(path):
    before=plain(path)
    if before.st_size>MAX_FILE: raise ReviewError("Source exceeds file bound.")
    with path.open("rb") as stream: data=stream.read(MAX_FILE+1)
    if len(data)!=before.st_size or plain(path).st_mtime_ns!=before.st_mtime_ns:
        raise ReviewError("Trusted source changed.")
    return hash_bytes(data)

def executable(name, selected=None):
    path=Path(selected or shutil.which(name) or "")
    if not path.is_absolute() or not path.is_file():
        raise ReviewError(f"Trusted {name} executable required.")
    if os.name=="nt" and path.suffix.lower()!=".exe":
        raise ReviewError(f"Choose a trusted {name}.exe, not a script or batch file.")
    return str(path.resolve())

@contextmanager
def external_environment():
    # PyInstaller Windows bundles alter the DLL search path. Restore normal
    # lookup while launching external tools, then restore our own setting.
    # GUI allows only one compiler worker at a time.
    if os.name=="nt" and getattr(sys,"frozen",False):
        import ctypes
        kernel=ctypes.windll.kernel32
        if not kernel.SetDllDirectoryW(None):
            raise ReviewError("Unable to prepare external compiler environment.")
        try:
            yield
        finally:
            kernel.SetDllDirectoryW(str(sys._MEIPASS))
    else:
        yield

def external_options():
    return {"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}

def compiler_env(lua=None):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("NQ_","LUA_INIT"))}
    if lua and getattr(sys,"frozen",False) and Path(lua).resolve()==(Path(sys._MEIPASS)/"nq-portable"/"compiler"/"lua.exe").resolve():
        # Only trusted staged local Lua modules and static bit32. Never use
        # ambient module search paths or external DLLs for the bundled tool.
        env={k:v for k,v in env.items() if not k.upper().startswith("LUA_")}
        env["LUA_PATH"]="./?.lua;./?/init.lua";env["LUA_CPATH"]=""
    env.update(NQ_VALIDATE_EXPECT_LEVEL_COUNT="58",NQ_STAGE3_PUBLIC_INDEX="1")
    return env

def preflight(lua,root):
    try:
        code="assert(_VERSION == 'Lua 5.1'); assert(require('bit32')); io.write('NQ_LUA51_READY')"
        with external_environment():
            result=subprocess.run([lua,"-e",code],cwd=root,env=compiler_env(lua),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=15,**external_options())
        if result.returncode or result.stdout!=b"NQ_LUA51_READY":
            raise ReviewError("Lua 5.1 with working bit32 is required.")
    except (OSError,subprocess.SubprocessError):
        raise ReviewError("Trusted Lua 5.1/bit32 preflight failed.") from None

def git(repo,*args,git_exe=None):
    try:
        with external_environment():
            return subprocess.check_output([executable("git",git_exe),"-C",str(repo),*args],stderr=subprocess.DEVNULL,timeout=20,**external_options())
    except (OSError,subprocess.SubprocessError):
        raise ReviewError("Trusted Git checkout required.") from None

def trusted_snapshot(repo,git_exe=None,baseline_sha=None):
    if baseline_sha is not None:
        from quest_manager_baseline import verify
        return verify(repo,baseline_sha)
    from quest_manager_correction_stage import snapshot
    return snapshot(repo,executable("git",git_exe))

def copy_trusted(repo,root,package,binding,git_exe=None,baseline_sha=None):
    snapshot=trusted_snapshot(repo,git_exe,baseline_sha)
    revision=snapshot["revision"];runtime=set(snapshot["runtime"])
    with zipfile.ZipFile(package) as z:
        manifest=json.loads(z.read(MANIFEST).decode("utf-8"),object_pairs_hook=_unique)
        expected={r["path"][len(PREFIX):]:r for r in manifest["files"] if r["path"].startswith(PREFIX)}
    if archive_hash(Path(package))!=binding["reviewZipSha256"] or set(expected)!=runtime:
        raise ReviewError("Review baseline inventory differs from trusted checkout.")
    for name in sorted(snapshot["files"]):
        relative_name(name);source=repo/name;target=root/name
        digest=sha_file(source)
        if digest!=snapshot["files"][name] or (name in expected and digest!=expected[name]["sha256"]):
            raise ReviewError("Review baseline bytes differ from trusted checkout.")
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
        if sha_file(target)!=digest: raise ReviewError("Trusted source changed during copy.")
    # The validator files are separate from the runtime inventory.
    for name in ROOTS|REQUIRED:
        if not (root/name).exists(): raise ReviewError("Incomplete trusted runtime.")
    return revision,expected

def projection(path):
    names,hidden,digest,structure=read_index(path,structure=True,include_absent=True)
    encoded=[];declared=None;done=False;relations={}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line=re.sub(r"\x1b\[[0-9;]*m","",raw).strip()
        line=re.sub(r"^[0-9T:.+-]+Z\s+","",line)
        m=re.fullmatch(r"NQ_STAGE3_LEVEL_INDEX count=([0-9]+) bytes_per_record=3",line)
        if m:
            if declared is not None or int(m[1])!=len(names): raise ReviewError("Invalid level projection.")
            declared=int(m[1])
        m=re.fullmatch(r"NQ_STAGE3_LEVELS ([0-9]+) ([0-9a-f]+)",line)
        if m:
            if declared is None or done or int(m[1])!=len(encoded)+1 or len(m[2])%6: raise ReviewError("Invalid level chunk.")
            encoded.extend(m[2][i:i+6] for i in range(0,len(m[2]),6))
        m=re.fullmatch(r"NQ_STAGE3_LEVEL_END count=([0-9]+)",line)
        if m:
            if done or declared!=int(m[1]) or len(encoded)!=declared: raise ReviewError("Incomplete levels.")
            done=True
        m=re.fullmatch(r"NQ_MANAGER_STAGE_REL (npc|gameobject) ([0-9]+) (questStarts|questEnds) ([-0-9,]+)",line)
        if m:
            key=(m[1],int(m[2]),m[3]);ids=[] if m[4]=="-" else list(map(int,m[4].split(",")))
            if key in relations or len(ids)!=len(set(ids)) or any(not 1<=q<=16777215 for q in ids): raise ReviewError("Invalid reverse links.")
            relations[key]=ids
    if not done: raise ReviewError("Complete level evidence required.")
    return names,hidden,structure,dict(zip(sorted(names),encoded)),relations,digest

def relation_plan(rows):
    result={}
    for q,data in rows.items():
        for label,field in (("startedBy","questStarts"),("finishedBy","questEnds")):
            for kind,suffix in (("npc","Npcs"),("gameobject","GameObjects")):
                for eid in data.get(label+suffix,[]): result.setdefault((kind,eid,field),set()).add(q)
    return result

def diagnostic(plan):
    lines=[]
    for kind,eid,field in sorted(plan):
        fn="QueryNPCSingle" if kind=="npc" else "QueryObjectSingle"
        lines.append(f"        do local query=QuestieDB.{fn}; local exists=query({eid},'name')~=nil; local list=exists and (query({eid},'{field}') or {{}}) or {{}}; print('NQ_MANAGER_STAGE_REL {kind} {eid} {field} '..(#list==0 and '-' or table.concat(list,','))) end")
    return chr(10).join(lines)

def run_compile(root,log,lua):
    env=compiler_env(lua)
    try:
        with log.open("wb") as stream:
            with external_environment():
                result=subprocess.run([lua,"cli/validate-335.lua"],cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=180,**external_options())
        if result.returncode or log.stat().st_size>MAX_BYTES:
            raise ReviewError("Isolated compiler refused the selected batch. No active package created.")
        return projection(log)
    except (OSError,subprocess.SubprocessError):
        raise ReviewError("Trusted Lua 5.1/bit32 compiler unavailable or timed out.") from None

def compare(base,staged,rows,plan,title_changes=None):
    names,hidden,structure,levels,relations,_=base
    nn,nh,ns,nl,nr,_=staged
    expected_names=dict(names);expected_names.update(title_changes or {})
    if set(nn)!=set(names)|set(rows) or nh!=hidden or any(nn[q]!=expected_names[q] or ns[q]!=structure[q] or nl[q]!=levels[q] for q in names):
        raise ReviewError("Existing compiled records, levels or blacklist changed.")
    if set(relations)!=set(plan) or set(nr)!=set(plan): raise ReviewError("Incomplete reverse link evidence.")
    for key,add in plan.items():
        old,new=relations[key],nr[key]
        if set(old)&add or new[:len(old)]!=old or set(new[len(old):])!=add or len(new)!=len(old)+len(add):
            raise ReviewError("Existing reverse relationships changed or additions missing.")
    for q,data in rows.items():
        expected=f"{data['requiredLevel']:02x}{data['questLevel']%65536:04x}"
        if nn[q]!=data["name"] or nl[q]!=expected: raise ReviewError("Compiled title or levels differ.")
        fields=ns[q]
        def ids(key): return ",".join(map(str,data.get(key,[]))) or "-"
        wanted=[ids("startedByNpcs")+"/"+ids("startedByGameObjects")+"/-",
                ids("finishedByNpcs")+"/"+ids("finishedByGameObjects")+"/-",
                ids("killNpcs"),ids("objectObjectives"),ids("itemObjectives")]
        if list(fields[:5])!=wanted or fields[5:8]!=("-","-","-"): raise ReviewError("Compiled objective or relationship mismatch.")
        # The real compiler encodes an absent parentQuest scalar as 0.
        if fields[13:16]!=(ids("preQuestSingle"),"-","0"):
            raise ReviewError("Compiled prerequisite relationship mismatch.")
        if fields[8:11]!=(str(data["requiredRaces"]),str(data["requiredClasses"]),str(data["zoneOrSort"])) or fields[16:20]!=("0","0","0","0"):
            raise ReviewError("Compiled ordinary restrictions differ.")

def compile_review(receipt,master,package,evidence,*,repo=None,git_exe=None,lua_exe=None,bundle_target=None,marker_selection=None,title_review=None,baseline_sha=None):
    if bundle_target is not None: bundle_target=test_bundle.target_path(bundle_target)
    repo=Path(repo or Path(__file__).resolve().parents[1]).resolve()
    if any(p.casefold() in ("addons","wtf") for p in repo.parts): raise ReviewError("Choose a separate trusted development checkout.")
    if baseline_sha is None:git_exe=executable("git",git_exe)
    lua_exe=executable("lua",lua_exe)
    binding=verify_receipt(receipt,master,package,evidence)
    doc,raw=load(master)
    if hash_bytes(raw)!=binding["masterFileSha256"]: raise ReviewError("Master changed.")
    by_id={r["id"]:r["sourceReview"] for r in doc["records"]}
    selected=[by_id[r["id"]] for r in binding["records"]]
    lua,report=generate(selected,Drafts(),evidence)
    if hash_bytes(lua.encode("ascii"))!=binding["candidateSha256"] or report["evidenceSha256"]!=binding["evidenceSha256"]:
        raise ReviewError("Candidate changed after confirmation.")
    original=projection(evidence)
    if original[-1]!=binding["evidenceSha256"]: raise ReviewError("Selected evidence changed.")
    rows={q:data for q,(data,_) in convert_batch(selected,original[0],original[1]).items()};plan=relation_plan(rows)
    source_plan=source_audit.plan(selected)
    title_binding=None;title_records=[];title_changes={}
    if title_review is not None:
        from quest_manager_correction_stage import inspect as inspect_titles
        from quest_manager_generate import guarded_pairs,lua_title
        if not isinstance(title_review,dict) or set(title_review)!={"inputs","binding"} or not isinstance(title_review["inputs"],list) or len(title_review["inputs"])!=3:
            raise ReviewError("Invalid reviewed title inputs.")
        if Path(title_review["inputs"][2]).resolve()!=Path(evidence).resolve():
            raise ReviewError("Title and new quest reviews require the same baseline evidence.")
        title_binding=inspect_titles(*title_review["inputs"],repo,git_exe,baseline_sha=baseline_sha)
        if title_binding!=title_review["binding"] or title_binding["proposal"]["mode"]!="source-title":
            raise ReviewError("Title review changed or is not a database title proposal.")
        title_records=title_binding["proposal"]["records"]
        for record in title_records:
            q=record["id"];op=record["operation"]
            if q in rows or q in original[1] or q not in original[0] or original[0][q]!=op["expected"]:
                raise ReviewError("Title correction overlaps or differs from reviewed baseline.")
            title_changes[q]=op["replacement"]
    with tempfile.TemporaryDirectory(prefix="nq-receipt-compile-") as directory:
        root=Path(directory);revision,expected=copy_trusted(repo,root,package,binding,git_exe,baseline_sha)
        if title_binding is not None:
            checkout=title_binding["checkout"]
            if checkout["revision"]!=revision or set(checkout["runtime"])!=set(expected) or any(sha_file(root/name)!=digest for name,digest in checkout["files"].items()):
                raise ReviewError("Title review checkout differs from addition checkout.")
        preflight(lua_exe,root)
        original_data=(root/DATA).read_bytes()
        validator=(root/VALIDATOR).read_text(encoding="utf-8")
        anchor="        check(Q(1203, \"questLevel\") == 35 and Q(1203, \"requiredLevel\") == 30, \"compiled 1203 levels 30/35\")"
        script=replace_once(validator,anchor,diagnostic(plan)+chr(10)+source_audit.diagnostic(source_plan)+chr(10)+anchor)
        (root/VALIDATOR).write_text(script,encoding="utf-8")
        base=run_compile(root,root/"baseline.log",lua_exe)
        base_sources=source_audit.read(root/"baseline.log",source_plan)
        if base[:4]!=original[:4]: raise ReviewError("Fresh compiled baseline differs from review evidence.")
        new_objects=object_provision.prepare([{**r,"dependencies":[e for e in r.get("dependencies",[]) if e["type"]=="gameobject"]} for r in selected],rows,base_sources)
        new_npcs,new_items=npc_item_provision.prepare(selected,rows,base_sources)
        new_entities={("gameobject",p["id"]) for p in new_objects}|{("npc",p["id"]) for p in new_npcs}|{("item",p["id"]) for p in new_items}
        if len(new_entities)>100:raise ReviewError("Combined new source batch limit.")
        marker_plans=marker_stage.select_reviewed(selected,base_sources,marker_selection) if marker_selection is not None else []
        marker_keys={(p["kind"],p["id"]) for p in marker_plans}
        rules=[f"assert(ALLOWED.questData[{q}]==nil); ALLOWED.questData[{q}]='*'" for q in rows]
        rules.extend(f"assert(ALLOWED.questData[{q}]==nil, 'protected title overlap'); ALLOWED.questData[{q}]={{[QK.name]=true}}" for q in title_changes)
        db_names={"npc":"npcData","gameobject":"objectData","item":"itemData"}
        for kind,eid in sorted({(k,n) for k,n,_ in plan}|marker_keys|new_entities):
            if (kind,eid) in new_entities:
                db=db_names[kind]
                rules.append(f"assert(ALLOWED.{db}[{eid}]==nil, 'protected source overlap'); ALLOWED.{db}[{eid}]='*'")
                continue
            db="npcData" if kind=="npc" else "objectData"
            keys={"questStarts":10,"questEnds":11} if kind=="npc" else {"questStarts":2,"questEnds":3}
            allowed={keys[f] for k,n,f in plan if (k,n)==(kind,eid)}
            if (kind,eid) in marker_keys: allowed.add(7 if kind=="npc" else 4)
            fields=",".join(f"[{field}]=true" for field in sorted(allowed))
            rules.append(f"assert(ALLOWED.{db}[{eid}]==nil, 'protected source overlap'); ALLOWED.{db}[{eid}]={{{fields}}}")
        marker="local failures, passes = {}, 0"
        script=replace_once(script,marker,chr(10).join(rules)+chr(10)+marker)
        checks=chr(10).join([*(f"    assert(QuestieDB.questData[{q}]==nil, 'inherited collision')" for q in rows),
                              *(f"    assert(QuestieDB.{db_names[kind]}[{q}]==nil, 'inherited source collision')" for kind,q in sorted(new_entities))])
        script=replace_once(script,"    local t0 = os.clock()",checks+chr(10)+"    local t0 = os.clock()")
        addition=chr(10).join(["","-- ISOLATED staging only; do not install.","do","local candidates=(function()",lua,"end)()",
            "local custom=assert(NQuestieCustomQuestData)",
            "assert(type(custom.revision)=='number' and type(custom.quests)=='table')",
            "for id in pairs(candidates) do assert(custom.quests[id]==nil,'custom collision') end",
            "for id,row in pairs(candidates) do custom.quests[id]=row end","custom.revision=custom.revision+1","end",""])
        if new_objects:
            from quest_manager_generate import lua_title
            addition+=object_provision.generate(new_objects)
            checks=chr(10).join(f"        assert(QuestieDB.QueryObjectSingle({p['id']},'name')=={lua_title(p['name'])} and QuestieDB.QueryObjectSingle({p['id']},'zoneID')=={p['zoneID']}, 'compiled object mismatch')" for p in new_objects)
            script=replace_once(script,anchor,checks+chr(10)+anchor)
        if new_npcs or new_items:
            addition+=npc_item_provision.generate(new_npcs,new_items)
            script=replace_once(script,anchor,npc_item_provision.checks(new_npcs,new_items)+chr(10)+anchor)
        staged_bytes=original_data+addition.encode("ascii")
        (root/DATA).write_bytes(staged_bytes);(root/VALIDATOR).write_text(script,encoding="utf-8")
        correction_bytes=None
        if marker_plans or title_records:
            additions=[]
            if title_records:
                candidate=guarded_pairs([f"    [{r['id']}] = {{{lua_title(r['operation']['expected'])}, {lua_title(r['operation']['replacement'])}}}," for r in title_records])
                additions.extend(["","-- ISOLATED reviewed database titles.","do","local candidate=(function()",candidate,"end)()",
                    "QuestieCompat.RegisterCorrection('questData',function()", "local db=QuestieLoader:ImportModule('QuestieDB')",
                    "local result,reason=candidate(db.questData,db.questKeys)","assert(result,reason)","return result","end)","end",""])
            for kind,db,keys in (("npc","npcData","npcKeys"),("gameobject","objectData","objectKeys")):
                batch=[p for p in marker_plans if p["kind"]==kind]
                if not batch: continue
                additions.extend(["","-- ISOLATED reviewed marker staging only.","do","local candidate=(function()",
                    marker_stage.generate(batch,kind),"end)()",
                    f"QuestieCompat.RegisterCorrection('{db}',function()",
                    "local db=QuestieLoader:ImportModule('QuestieDB')",
                    f"local result,reason=candidate(db.{db},db.{keys})","assert(result,reason)","return result","end)","end",""])
            correction_bytes=(root/CORRECTION).read_bytes()+chr(10).join(additions).encode("ascii")
            (root/CORRECTION).write_bytes(correction_bytes)
        staged=run_compile(root,root/"staged.log",lua_exe)
        compare(base,staged,rows,plan,title_changes)
        staged_sources=source_audit.read(root/"staged.log",source_plan)
        expected_sources={key:dict(value) for key,value in base_sources.items()}
        for p in new_objects:
            expected_sources["gameobject",p["id"]]={"exists":True,"points":object_provision.expected_points(p),"drops":[]}
        for p in new_npcs:
            expected_sources["npc",p["id"]]={"exists":True,"points":object_provision.expected_points(p),"drops":[]}
        for p in new_items:
            expected_sources["item",p["id"]]={"exists":True,"points":[],"drops":sorted((key,q) for key in ("npcDrops","objectDrops") for q in p[key])}
        for p in marker_plans:
            expected_sources[p["kind"],p["id"]]["points"]=marker_stage.expected_points(p)
        if staged_sources!=expected_sources: raise ReviewError("Unexpected compiled source or marker change.")
        source_review=source_audit.reconcile(selected,staged_sources)
        for name,entry in expected.items():
            wanted=hash_bytes(staged_bytes) if name==DATA.as_posix() else entry["sha256"]
            if correction_bytes is not None and name==CORRECTION.as_posix(): wanted=hash_bytes(correction_bytes)
            if sha_file(root/name)!=wanted or sha_file(repo/name)!=entry["sha256"]: raise ReviewError("Unexpected runtime file change.")
        if verify_receipt(receipt,master,package,evidence)!=binding: raise ReviewError("Bound inputs changed.")
        if title_binding is not None and inspect_titles(*title_review["inputs"],repo,git_exe,baseline_sha=baseline_sha)!=title_binding:
            raise ReviewError("Bound title inputs changed.")
        result={"format":"naxx-quest-compile-report-v1","binding":binding,"trustedCheckout":revision,
                "compilerValidation":"passed-isolated","baselineCompiledSha256":base[-1],"stagedCompiledSha256":staged[-1],
                "stagedCustomDataSha256":hash_bytes(staged_bytes),"baselineRuntimeSha256":hash_bytes(json_bytes({name:entry["sha256"] for name,entry in expected.items()})),"existingRecords":len(base[0]),
                "addedRecords":sorted(rows),"protectedHiddenIds":len(base[1]),"sourceMarkerReview":source_review,
                "generationApproved":False,"installationApproved":False,"nativeValidation":"pending",
                "limitations":["Static compiler proof only; maps, loot, scripted credit and live progression remain unverified.",
                               "Overlapping established correction sources refused; native installation not approved."]}
        if new_entities:
            result["sourceProvisioning"]={"status":"passed-isolated","objects":new_objects,"npcs":new_npcs,"items":new_items,"nativeValidation":"pending","installationApproved":False}
        if marker_plans:
            result["markerStaging"]={"status":"passed-isolated","selected":[{"kind":p["kind"],"id":p["id"],"proposal":p["proposal"]} for p in marker_plans],
                                     "stagedCorrectionSha256":hash_bytes(correction_bytes),"nativeValidation":"pending","installationApproved":False}
        if title_records:
            result["titleStaging"]={"status":"passed-isolated","binding":title_binding,"changedIds":sorted(title_changes),
                                    "stagedCorrectionSha256":hash_bytes(correction_bytes),"nativeValidation":"pending","installationApproved":False}
        if baseline_sha is not None:
            fresh=trusted_snapshot(repo,git_exe,baseline_sha)
            if fresh["revision"]!=revision or set(fresh["runtime"])!=set(expected) or any(fresh["files"][n]!=entry["sha256"] for n,entry in expected.items()):
                raise ReviewError("Portable baseline changed during compilation.")
        if bundle_target is not None:
            test_bundle.build(bundle_target,root,repo,expected,result)
        return result


def compare_existing(row,title,fields,levels):
    """Compare observable source fields to the compiled structural index.

    The index lacks objective counts, full condition/script semantics and
    map/loot evidence. A matching projection never means full equivalence.
    Preserve order; a nil compiled scalar is not guessed to mean zero.
    """
    from quest_manager_review import MAX_ID
    differences=[];unavailable=[]
    source=row.get("source") or {};addon=row.get("addon") or {}
    def check(label,actual,expected):
        if expected is None:
            unavailable.append(label)
        elif actual!=expected:
            differences.append({"field":label,"questie":actual,"world":expected})
    def number(record,key,lo,hi):
        value=record.get(key)
        if type(value) is str and re.fullmatch(r"-?[0-9]{1,10}",value): value=int(value)
        return value if type(value) is int and lo<=value<=hi else None
    def scalar(record,key,lo,hi):
        value=number(record,key,lo,hi)
        return str(value) if value is not None else None
    def objective_ids(kind):
        values=[]
        for index in range(1,7 if kind=="item" else 5):
            key=("RequiredItemId" if kind=="item" else "RequiredNpcOrGo")+str(index)
            eid=number(source,key,-MAX_ID if kind!="item" else 0,MAX_ID)
            if eid is None:return None
            if (kind=="item" and eid>0) or (kind=="npc" and eid>0) or (kind=="gameobject" and eid<0):
                values.append(str(abs(eid)))
        return ",".join(values) or "-"
    def links(direction):
        # Source review marks unobserved tables explicitly; absence is not
        # evidence of an empty group. Item starters are outside this comparison.
        if not isinstance(row.get("relationships"),dict) or not row["relationships"].get(direction):
            return None
        observed=row["relationships"][direction]
        if any(e.get("type") not in ("npc","gameobject") or type(e.get("id")) is not int or not 1<=e["id"]<=MAX_ID for e in observed):
            return None
        return "/".join(",".join(str(e["id"]) for e in observed if e["type"]==kind) or "-" for kind in ("npc","gameobject"))
    check("Quest title",title,source.get("LogTitle"))
    if fields is None or levels is None:
        unavailable.append("Compiled structural and level evidence")
    else:
        required=int(levels[:2],16);quest=int(levels[2:],16)
        if quest>=32768:quest-=65536
        check("Minimum level",required,number(source,"MinLevel",0,255))
        check("Quest level",quest,number(source,"QuestLevel",-32768,32767))
        for index,label,direction in ((0,"NPC / gameobject starters","starts"),(1,"NPC / gameobject finishers","ends")):
            check(label,"/".join(fields[index].split("/")[:2]),links(direction))
        for index,kind,label in ((2,"npc","NPC objective IDs"),(3,"gameobject","Gameobject objective IDs"),(4,"item","Item objective IDs")):
            check(label,fields[index],objective_ids(kind))
        for index,label,record,key,lo,hi in (
            (8,"Race mask",source,"AllowableRaces",0,4294967295),
            (9,"Class mask",addon,"AllowableClasses",0,4294967295),
            (10,"Zone or quest sort",source,"QuestSortID",-32768,32767),
            (11,"Source item",source,"StartItem",0,MAX_ID),
            (16,"Quest flags",source,"Flags",0,4294967295),
            (17,"Special flags",addon,"SpecialFlags",0,4294967295)):
            check(label,fields[index],scalar(record,key,lo,hi))
    return {"differences":differences,"unavailable":unavailable,
            "scope":"Observed structural fields only; differences are review candidates, not automatic errors.",
            "notCompared":"Objective counts, chain semantics, conditions, scripted credit, loot, maps, localisation and live progression remain unverified."}

def classify_guided(records,names,hidden,structure=None,levels=None):
    """Every imported ID gets a disposition. Existing/uncertain is not unchanged."""
    from quest_manager_ordinary import PROTECTED
    from quest_manager_review import EXCLUDED,MAX_ID
    if not 1<=len(records)<=100: raise ReviewError("Import up to 100 quests first.")
    eligible=[];outcomes=[];seen=set()
    for row in records:
        qid=row.get("id")
        if type(qid) is not int or not 1<=qid<=MAX_ID or qid in seen:
            raise ReviewError("Invalid or duplicate imported quest ID.")
        seen.add(qid)
    chain_results={}
    for component in linked_components(records):
        error=None
        try:
            convert_batch(component,names,hidden)
        except ReviewError as exc:
            error=str(exc)
        for row in component:chain_results[row["id"]]=error
    seen.clear()
    for row in records:
        qid=row.get("id")
        if type(qid) is not int or not 1<=qid<=MAX_ID or qid in seen:
            raise ReviewError("Invalid or duplicate imported quest ID.")
        seen.add(qid)
        title=(row.get("source") or {}).get("LogTitle",row.get("name","Unknown"))
        result={"id":qid,"title":title}
        if qid in hidden or qid in PROTECTED or qid in EXCLUDED or row.get("status")=="Excluded":
            result.update(status="Protected",reason="Established exclusion or dedicated custom path; no automatic change.")
        elif row.get("status")!="Review required":
            result.update(status="Unavailable",reason="Source record not verified; no change.")
        elif qid in names:
            comparison=compare_existing(row,names[qid],(structure or {}).get(qid),(levels or {}).get(qid))
            count=len(comparison["differences"]);unknown=len(comparison["unavailable"])
            result.update(status="Existing quest",effectiveTitle=names[qid],comparison=comparison,
                          reason=f"{count} observed field difference(s); {unknown} unavailable comparison field(s). Existing record preserved.")
        elif qid in chain_results:
            if chain_results[qid]:
                result.update(status="Needs review",reason="Complete linked chain not generated: "+chain_results[qid])
            else:
                eligible.append(row)
                result.update(status="New quest",reason="Supported complete linear chain; isolated compiler review required.")
        else:
            try:
                convert(row)
            except ReviewError as exc:
                result.update(status="Needs review",reason=str(exc))
            else:
                eligible.append(row)
                result.update(status="New quest",reason="Supported ordinary addition; isolated compiler review required.")
        outcomes.append(result)
    return eligible,outcomes

def prepare_guided(records, *, repo, git_exe=None, lua_exe=None,baseline_sha=None):
    """Prepare internal review evidence from an explicitly trusted checkout.

    Caller confirms isolated preparation before invoking this; the returned
    workspace must remain alive until the final review completes or is cancelled.
    No server access, active addon writes or release approval.
    """
    from quest_manager_addon_backup import MAX_FILES, MAX_TOTAL
    from quest_manager_master import save as save_master
    from quest_manager_package import build as build_review
    from quest_manager_approval import inspect, save as save_receipt
    repo=Path(repo).resolve()
    if any(p.casefold() in ("addons","wtf") for p in repo.parts):
        raise ReviewError("Choose a separate trusted development checkout.")
    if baseline_sha is None:git_exe=executable("git",git_exe)
    lua_exe=executable("lua",lua_exe)
    if not 1<=len(records)<=100: raise ReviewError("Import up to 100 quests first.")
    workspace=tempfile.TemporaryDirectory(prefix="nq-guided-private-")
    try:
        root=Path(workspace.name);baseline=root/"Questie-335";compiler=root/"compiler"
        baseline.mkdir();compiler.mkdir()
        snapshot=trusted_snapshot(repo,git_exe,baseline_sha)
        revision=snapshot["revision"];runtime=set(snapshot["runtime"]);hashes=snapshot["files"]
        for name,digest in sorted(hashes.items()):
            source=repo/name
            for parent in source.parents:
                if parent==repo: break
                plain(parent,True)
            if sha_file(source)!=digest:raise ReviewError("Trusted source changed during copy.")
            destination=compiler/name
            destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,destination)
            if sha_file(destination)!=digest: raise ReviewError("Trusted source changed during copy.")
            if name in runtime:
                destination=baseline/name
                destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,destination)
                if sha_file(destination)!=digest: raise ReviewError("Trusted runtime changed during copy.")
        baseline_inventory(baseline)
        preflight(lua_exe,compiler)
        evidence=root/"baseline.log"
        run_compile(compiler,evidence,lua_exe)
        names,hidden,structure,levels,_,_=projection(evidence)
        eligible,outcomes=classify_guided(records,names,hidden,structure,levels)
        # A separate, explicitly confirmed title-only update keeps existing
        # records and additions independent until a combined compiler exists.
        from quest_manager_generate import lua_title
        from quest_manager_master import entry as master_entry
        from quest_manager_correction_review import prepare as prepare_titles, save as save_titles
        from quest_manager_correction_stage import inspect as inspect_titles
        title_rows=[];title_review=None
        by_id={row["id"]:row for row in records}
        for outcome in outcomes:
            if outcome["status"]!="Existing quest": continue
            if not any(d["field"]=="Quest title" for d in outcome["comparison"]["differences"]): continue
            row=by_id[outcome["id"]]
            try:
                lua_title(outcome["title"]);lua_title(outcome["effectiveTitle"]);master_entry(row)
            except ReviewError:
                continue
            title_rows.append(row)
        if title_rows:
            title_master=root/"titles.nqmaster.json";title_proposal=root/"titles.nqcorrection.json"
            try:
                save_master(title_master,title_rows,Drafts())
                title_ids=[row["id"] for row in title_rows]
                reason="Owner-selected database title comparison; isolated testing only."
                review=prepare_titles(title_master,evidence,title_ids,mode="source-title",reason=reason)
                save_titles(title_proposal,title_master,evidence,title_ids,mode="source-title",reason=reason,expected=review)
                binding=inspect_titles(title_proposal,title_master,evidence,repo,git_exe,baseline_sha=baseline_sha)
                if binding["checkout"]["revision"]!=revision or binding["checkout"]["files"]!=hashes:
                    raise ReviewError("Trusted checkout changed during title review.")
                title_review={"inputs":[str(title_proposal),str(title_master),str(evidence)],"binding":binding}
            except ReviewError:
                # A title proposal must not block independent supported additions.
                title_review=None
        if not eligible:
            return workspace,(),{"addedRecords":[],"guidedOutcomes":outcomes,"guidedTitleReview":title_review,"installationApproved":False}
        master_path=root/"review.nqmaster.json";package=root/"review.nqreview.zip";receipt=root/"review.nqapproval.json"
        save_master(master_path,eligible,Drafts())
        build_review(baseline,package,eligible,Drafts(),evidence)
        binding=inspect(master_path,package,evidence)
        save_receipt(receipt,master_path,package,evidence,confirmed_binding=binding)
        if trusted_snapshot(repo,git_exe,baseline_sha)!=snapshot:
            raise ReviewError("Trusted checkout changed; prepare again.")
        inputs=(str(receipt),str(master_path),str(package),str(evidence))
        report=compile_review(*inputs,repo=repo,git_exe=git_exe,lua_exe=lua_exe,baseline_sha=baseline_sha)
        report["guidedOutcomes"]=outcomes
        report["guidedTitleReview"]=title_review
        return workspace,inputs,report
    except BaseException:
        workspace.cleanup()
        raise


def save_report(target,receipt,master,package,evidence,*,repo=None,git_exe=None,lua_exe=None):
    target=Path(target)
    if target.exists() or not target.name.lower().endswith(SUFFIX) or any(p.casefold() in ("addons","wtf") for p in target.resolve().parts):
        raise ReviewError("Choose a new offline .nqcompile.json report.")
    report=compile_review(receipt,master,package,evidence,repo=repo,git_exe=git_exe,lua_exe=lua_exe)
    publish(target,json_bytes(report))
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("receipt","master","package","evidence","output"): parser.add_argument(name)
    parser.add_argument("--checkout");parser.add_argument("--git-exe");parser.add_argument("--lua-exe");parser.add_argument("--test-bundle",action="store_true")
    args=parser.parse_args()
    try:
        if args.test_bundle:
            compile_review(args.receipt,args.master,args.package,args.evidence,repo=args.checkout,git_exe=args.git_exe,lua_exe=args.lua_exe,bundle_target=args.output)
            print("Private compiler-validated test bundle saved; no installation approval.")
        else:
            save_report(args.output,args.receipt,args.master,args.package,args.evidence,repo=args.checkout,git_exe=args.git_exe,lua_exe=args.lua_exe)
            print("Isolated compiler report saved; no installation approval.")
    except (ReviewError,OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile) as exc:
        parser.exit(1,str(exc) if isinstance(exc,ReviewError) else "Isolated compilation refused.")

if __name__=="__main__": main()
