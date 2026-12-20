"""Compiler-validated disposable test bundle and exact rollback reference.
No live extraction, installation or release approval.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import shutil
import zipfile
from quest_manager_addon_backup import plain, relative_name, MAX_FILE, MAX_FILES, MAX_TOTAL, REQUIRED, inventory
from quest_manager_draft_file import _unique
from quest_manager_package import ROOTS, EXTENSIONS, json_bytes, hash_bytes
from quest_manager_review import ReviewError

FORMAT="naxx-quest-test-bundle-v1"
SUFFIX=".nqtest.zip"
STAGED="test-only/Questie-335/"
ROLLBACK="rollback-reference/Questie-335/"
DATA="Compat/NQuestieCustomQuestData.lua"
CORRECTION="Compat/NQuestieExistingQuestCorrections.lua"
MANIFEST="manifest.json"
REPORT="compiler-report.json"
NOTICE="READ-ME.txt"
MAX_META=8*1024*1024

def target_path(path):
    target=Path(path)
    plain(target.parent,True)
    if target.exists() or target.is_symlink() or not target.name.lower().endswith(SUFFIX) or any(p.casefold() in ("addons","wtf") for p in target.resolve().parts):
        raise ReviewError("Choose a new offline .nqtest.zip outside AddOns and WTF.")
    return target

def runtime_name(name):
    path=relative_name(name)
    if name not in REQUIRED and (len(path.parts)<2 or path.parts[0] not in ROOTS or path.suffix.lower() not in EXTENSIONS):
        raise ReviewError("Unsupported test bundle member.")

def staged_hashes(report):
    """Accept exactly the existing quest-only or reviewed quest+marker scope."""
    if isinstance(report,dict) and report.get("format")=="naxx-quest-title-compile-v1":
        binding=report.get("binding")
        if (report.get("compilerValidation")!="passed-isolated" or report.get("generationApproved") is not False or
                report.get("installationApproved") is not False or report.get("nativeValidation")!="pending" or
                not isinstance(binding,dict) or binding.get("scope")!="isolated-title-compiler-only" or
                binding.get("installationApproved") is not False or binding.get("generationApproved") is not False):
            raise ReviewError("Invalid isolated title compiler report.")
        proposal=binding.get("proposal",{})
        ids=report.get("changedIds")
        records=proposal.get("records")
        if (proposal.get("mode") not in ("title","source-title") or not isinstance(ids,list) or not 1<=len(ids)<=100 or
                any(type(q) is not int or not 1<=q<=16777215 for q in ids) or sorted(set(ids))!=ids or
                not isinstance(records,list) or len(records)!=len(ids)):
            raise ReviewError("Invalid reviewed title scope.")
        from quest_manager_ordinary import PROTECTED
        from quest_manager_review import EXCLUDED
        from quest_manager_generate import lua_title
        for q,record in zip(ids,records):
            op=record.get("operation",{})
            if record.get("id")!=q or q in PROTECTED or q in EXCLUDED or set(op)!={"field","expected","replacement"} or op["field"]!="name" or op["expected"]==op["replacement"]:
                raise ReviewError("Invalid title correction identity.")
            lua_title(op["expected"]);lua_title(op["replacement"])
        digest=report.get("stagedCorrectionSha256")
        if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
            raise ReviewError("Invalid staged title correction hash.")
        return {CORRECTION:digest}
    if not isinstance(report,dict) or report.get("format")!="naxx-quest-compile-report-v1" or report.get("compilerValidation")!="passed-isolated" or report.get("generationApproved") is not False or report.get("installationApproved") is not False or report.get("nativeValidation")!="pending":
        raise ReviewError("Missing matching isolated compiler report.")
    hashes={DATA:report.get("stagedCustomDataSha256")}
    if "markerStaging" in report:
        marker=report["markerStaging"]
        if not isinstance(marker,dict) or set(marker)!={"status","selected","stagedCorrectionSha256","nativeValidation","installationApproved"} or marker["status"]!="passed-isolated" or marker["nativeValidation"]!="pending" or marker["installationApproved"] is not False:
            raise ReviewError("Invalid isolated marker staging report.")
        selected=marker["selected"]
        if not isinstance(selected,list) or not 1<=len(selected)<=100:
            raise ReviewError("Missing reviewed marker selection.")
        seen=set()
        for entry in selected:
            if not isinstance(entry,dict) or set(entry)!={"kind","id","proposal"} or entry["kind"] not in ("npc","gameobject") or type(entry["id"]) is not int or not 1<=entry["id"]<=16777215 or not isinstance(entry["proposal"],dict):
                raise ReviewError("Invalid reviewed marker identity.")
            key=(entry["kind"],entry["id"])
            if key in seen: raise ReviewError("Duplicate marker identity.")
            seen.add(key)
            proposal=entry["proposal"]
            if proposal.get("markerApproval") is not False or proposal.get("nativeValidation")!="pending" or not isinstance(proposal.get("proposedAppend"),list) or not proposal["proposedAppend"] or proposal.get("unresolved")!=[]:
                raise ReviewError("Invalid reviewed marker proposal.")
        hashes[CORRECTION]=marker["stagedCorrectionSha256"]
    if "titleStaging" in report:
        title=report["titleStaging"]
        if not isinstance(title,dict) or set(title)!={"status","binding","changedIds","stagedCorrectionSha256","nativeValidation","installationApproved"} or title["status"]!="passed-isolated" or title["nativeValidation"]!="pending" or title["installationApproved"] is not False:
            raise ReviewError("Invalid combined title staging report.")
        # Reuse the strict title-only scope validator. Both correction types
        # share the exact same final append-only correction file.
        scope=staged_hashes({"format":"naxx-quest-title-compile-v1","compilerValidation":"passed-isolated",
            "generationApproved":False,"installationApproved":False,"nativeValidation":"pending",
            "binding":title["binding"],"changedIds":title["changedIds"],"stagedCorrectionSha256":title["stagedCorrectionSha256"]})
        added=report.get("addedRecords")
        if not isinstance(added,list) or set(added)&set(title["changedIds"]):
            raise ReviewError("Combined title and addition identities overlap.")
        if CORRECTION in hashes and hashes[CORRECTION]!=scope[CORRECTION]:
            raise ReviewError("Combined correction hash differs across scopes.")
        hashes.update(scope)
    if any(not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}",value) for value in hashes.values()):
        raise ReviewError("Invalid staged file hash.")
    return hashes

def verified_open(z):
    infos=z.infolist();found={};folded=set();total=0;directories={}
    if not 1<=len(infos)<=2*MAX_FILES+3: raise ReviewError("Invalid bundle count.")
    for info in infos:
        name=info.filename;relative_name(name)
        prefix=next((p for p in (STAGED,ROLLBACK) if name.startswith(p)),None)
        if prefix: runtime_name(name[len(prefix):])
        elif name not in (MANIFEST,REPORT,NOTICE): raise ReviewError("Unexpected bundle member.")
        if name.casefold() in folded or info.is_dir() or info.flag_bits&1 or (info.external_attr>>16)&0o170000 not in (0,0o100000):
            raise ReviewError("Duplicate, encrypted or nonregular member.")
        parts=name.split("/")
        for j in range(1,len(parts)):
            directory="/".join(parts[:j]);key=directory.casefold()
            if key in folded or (key in directories and directories[key]!=directory):
                raise ReviewError("Conflicting or case-ambiguous bundle paths.")
            directories[key]=directory
        if name.casefold() in directories: raise ReviewError("Bundle file/directory collision.")
        total+=info.file_size
        if info.file_size>(MAX_FILE if prefix else MAX_META) or total>2*MAX_TOTAL+3*MAX_META:
            raise ReviewError("Bundle exceeds supported size.")
        found[name]=info;folded.add(name.casefold())
    if not {MANIFEST,REPORT,NOTICE}.issubset(found): raise ReviewError("Missing bundle metadata.")
    doc=json.loads(z.read(MANIFEST).decode("utf-8"),object_pairs_hook=_unique)
    if not isinstance(doc,dict) or set(doc)!={"format","status","installationApproved","files"} or doc["format"]!=FORMAT or doc["status"]!="compiler-validated-test-only" or doc["installationApproved"] is not False or not isinstance(doc["files"],list):
        raise ReviewError("Unsupported test bundle manifest.")
    indexed={}
    for row in doc["files"]:
        if not isinstance(row,dict) or set(row)!={"path","size","sha256"}: raise ReviewError("Malformed bundle manifest.")
        name=row["path"]
        if not isinstance(name,str) or name==MANIFEST or name in indexed or name not in found or type(row["size"]) is not int or row["size"]!=found[name].file_size or not isinstance(row["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",row["sha256"]):
            raise ReviewError("Bundle manifest mismatch.")
        indexed[name]=row
    if set(indexed)!=set(found)-{MANIFEST}: raise ReviewError("Bundle inventory mismatch.")
    for name,row in indexed.items():
        digest=hashlib.sha256();count=0
        with z.open(name) as stream:
            for block in iter(lambda:stream.read(1024*1024),b""):
                count+=len(block)
                if count>row["size"]: raise ReviewError("Bundle member exceeds declared size.")
                digest.update(block)
        if count!=row["size"] or digest.hexdigest()!=row["sha256"]: raise ReviewError("Bundle integrity check failed.")
    old={name[len(ROLLBACK):]:row for name,row in indexed.items() if name.startswith(ROLLBACK)}
    new={name[len(STAGED):]:row for name,row in indexed.items() if name.startswith(STAGED)}
    if len(old)>MAX_FILES or set(old)!=set(new) or not (REQUIRED|{DATA}).issubset(old) or not ROOTS.issubset({p.split("/")[0] for p in old}):
        raise ReviewError("Incomplete or mismatched runtime inventories.")
    if any(sum(r["size"] for r in collection.values())>MAX_TOTAL for collection in (old,new)): raise ReviewError("Runtime exceeds supported size.")
    changed=sorted(name for name in old if old[name]["sha256"]!=new[name]["sha256"])
    report=json.loads(z.read(REPORT).decode("utf-8"),object_pairs_hook=_unique)
    hashes=staged_hashes(report)
    if set(changed)!=set(hashes):
        raise ReviewError("Unexpected staged runtime changes.")
    for name,digest in hashes.items():
        if new[name]["sha256"]!=digest:
            raise ReviewError("Staged bytes differ from compiler report.")
        base=z.read(ROLLBACK+name);candidate=z.read(STAGED+name)
        if not candidate.startswith(base) or len(candidate)<=len(base):
            raise ReviewError("Original custom data or corrections not preserved.")
    if report.get("baselineRuntimeSha256")!=hash_bytes(json_bytes({name:row["sha256"] for name,row in old.items()})):
        raise ReviewError("Rollback reference differs from compiled baseline.")
    return {"runtimeFiles":len(old),"changedFiles":changed,"installationApproved":False,"nativeValidation":"pending"},indexed

def verify(path):
    """Check exact member inventory and staged/baseline relationship; no extraction."""
    try:
        if plain(Path(path)).st_size>2*MAX_TOTAL+32*1024*1024: raise ReviewError("Oversized test bundle.")
        with zipfile.ZipFile(path) as z:
            return verified_open(z)[0]
    except ReviewError: raise
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,NotImplementedError,zipfile.BadZipFile,RecursionError):
        raise ReviewError("Unable to verify private test bundle.") from None

def build(target,root,repo,expected,report):
    """Internal publisher called only after successful live compiler checks."""
    target=target_path(target);tmp=None
    try:
        hashes=staged_hashes(report)
        if not set(hashes).issubset(expected):
            raise ReviewError("Staged file missing from original inventory.")
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix=".nqtest-",suffix=".tmp",delete=False) as stream: tmp=Path(stream.name)
        manifest=[]
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for prefix,source in ((ROLLBACK,repo),(STAGED,root)):
                for name,entry in sorted(expected.items()):
                    runtime_name(name);path=source/name;before=plain(path)
                    if before.st_size>MAX_FILE: raise ReviewError("Oversized runtime file.")
                    wanted=hashes.get(name,entry["sha256"]) if prefix==STAGED else entry["sha256"]
                    digest=hashlib.sha256();count=0;member=prefix+name
                    with path.open("rb") as inp,z.open(member,"w") as out:
                        for block in iter(lambda:inp.read(1024*1024),b""):
                            count+=len(block)
                            if count>before.st_size: raise ReviewError("Runtime changed during assembly.")
                            digest.update(block);out.write(block)
                    if count!=before.st_size or plain(path).st_mtime_ns!=before.st_mtime_ns or digest.hexdigest()!=wanted:
                        raise ReviewError("Runtime bytes changed after compiler validation.")
                    manifest.append({"path":member,"size":count,"sha256":wanted})
            notice=("PRIVATE TEST ONLY. NOT APPROVED FOR INSTALLATION OR RELEASE."+chr(10)+
                    "test-only contains the compiled test addon source; rollback-reference contains the original baseline."+chr(10)+
                    "Do not extract into live AddOns or WTF. Native gameplay and owner approval remain required."+chr(10)+
                    "Keep independent addon and SavedVariables backups. Checksums are not authenticated signatures."+chr(10)).encode("ascii")
            for name,data in ((REPORT,json_bytes(report)),(NOTICE,notice)):
                if len(data)>MAX_META: raise ReviewError("Oversized test metadata.")
                z.writestr(name,data);manifest.append({"path":name,"size":len(data),"sha256":hash_bytes(data)})
            z.writestr(MANIFEST,json_bytes({"format":FORMAT,"status":"compiler-validated-test-only","installationApproved":False,"files":manifest}))
        result=verify(tmp)
        with tmp.open("rb+") as stream: os.fsync(stream.fileno())
        os.link(tmp,target)
        return result
    except ReviewError: raise
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile):
        raise ReviewError("Unable to publish new verified test bundle.") from None
    finally:
        if tmp is not None:
            try: tmp.unlink(missing_ok=True)
            except OSError: pass

def recover(path,destination,*,staged=False):
    """Recover exactly one verified copy into a new offline wrapper directory.
    The wrapper retains the compiler report and a clear test-only notice.
    Never use ZipFile.extract, execute Lua, or replace existing files.
    """
    made=False
    try:
        source=Path(path);target=Path(destination)
        if type(staged) is not bool: raise ReviewError("Choose one recovery copy.")
        plain(target.parent,True)
        # Reject links/reparse points along the chosen parent path as well.
        for parent in target.absolute().parents: plain(parent,True)
        target=target.resolve()
        if target.exists() or target.is_symlink() or any(p.casefold() in ("addons","wtf") for p in target.parts):
            raise ReviewError("Choose a new offline recovery folder outside AddOns and WTF.")
        relative_name(target.name)
        before=plain(source)
        if before.st_size>2*MAX_TOTAL+32*1024*1024: raise ReviewError("Oversized test bundle.")
        prefix=STAGED if staged else ROLLBACK
        with source.open("rb") as stream,zipfile.ZipFile(stream) as z:
            result,indexed=verified_open(z)
            selected={name[len(prefix):]:row for name,row in indexed.items() if name.startswith(prefix)}
            if len(selected)!=result["runtimeFiles"]: raise ReviewError("Incomplete selected recovery.")
            target.mkdir();made=True
            addon=target/"Questie-335";addon.mkdir()
            for name,row in sorted(selected.items()):
                runtime_name(name);out=addon/name;out.parent.mkdir(parents=True,exist_ok=True)
                digest=hashlib.sha256();count=0
                with z.open(prefix+name) as inp,out.open("xb") as handle:
                    for block in iter(lambda:inp.read(1024*1024),b""):
                        count+=len(block)
                        if count>row["size"]: raise ReviewError("Recovery file exceeds expected size.")
                        digest.update(block);handle.write(block)
                    handle.flush();os.fsync(handle.fileno())
                if count!=row["size"] or digest.hexdigest()!=row["sha256"]:
                    raise ReviewError("Recovery file integrity check failed.")
            if inventory(addon)!={name:row["size"] for name,row in selected.items()}:
                raise ReviewError("Recovered runtime inventory differs.")
            for name,row in selected.items():
                with (addon/name).open("rb") as handle:
                    digest=hashlib.sha256()
                    for block in iter(lambda:handle.read(1024*1024),b""): digest.update(block)
                if digest.hexdigest()!=row["sha256"]: raise ReviewError("Recovered file verification failed.")
            report=z.read(REPORT)
            if hash_bytes(report)!=indexed[REPORT]["sha256"]: raise ReviewError("Compiler report changed.")
            after=plain(source)
            if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
                raise ReviewError("Bundle changed during recovery.")
            notice=("OFFLINE RECOVERY COPY ONLY. NOT APPROVED FOR INSTALLATION OR RELEASE."+chr(10)+
                    ("Recovered staged test data; native gameplay approval pending." if staged else "Recovered exact original baseline reference; not necessarily the currently installed addon.")+chr(10)+
                    "Keep independent addon and SavedVariables backups."+chr(10)).encode("ascii")
            metadata={"format":"naxx-quest-offline-recovery-v1","copy":"staged" if staged else "rollback-reference",
                      "installationApproved":False,"files":[{"path":name,"size":row["size"],"sha256":row["sha256"]} for name,row in sorted(selected.items())]}
            for name,data in ((REPORT,report),(NOTICE,notice),("recovery-manifest.json",json_bytes(metadata))):
                with (target/name).open("xb") as handle:
                    handle.write(data);handle.flush();os.fsync(handle.fileno())
        return result
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,NotImplementedError,zipfile.BadZipFile,RecursionError,ReviewError) as error:
        if made: shutil.rmtree(target,ignore_errors=True)
        if isinstance(error,ReviewError): raise
        raise ReviewError("Offline test bundle recovery failed; no existing files replaced.") from None
