"""Compiler-validated disposable test bundle and exact rollback reference.
No live extraction, installation or release approval.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile
from quest_manager_addon_backup import plain, relative_name, MAX_FILE, MAX_FILES, MAX_TOTAL, REQUIRED
from quest_manager_draft_file import _unique
from quest_manager_package import ROOTS, EXTENSIONS, json_bytes, hash_bytes
from quest_manager_review import ReviewError

FORMAT="naxx-quest-test-bundle-v1"
SUFFIX=".nqtest.zip"
STAGED="test-only/Questie-335/"
ROLLBACK="rollback-reference/Questie-335/"
DATA="Compat/NQuestieCustomQuestData.lua"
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

def verify(path):
    """Check exact member inventory and staged/baseline relationship; no extraction."""
    try:
        if plain(Path(path)).st_size>2*MAX_TOTAL+32*1024*1024: raise ReviewError("Oversized test bundle.")
        with zipfile.ZipFile(path) as z:
            infos=z.infolist();found={};folded=set();total=0
            if not 1<=len(infos)<=2*MAX_FILES+3: raise ReviewError("Invalid bundle count.")
            for info in infos:
                name=info.filename;relative_name(name)
                prefix=next((p for p in (STAGED,ROLLBACK) if name.startswith(p)),None)
                if prefix: runtime_name(name[len(prefix):])
                elif name not in (MANIFEST,REPORT,NOTICE): raise ReviewError("Unexpected bundle member.")
                if name.casefold() in folded or info.is_dir() or info.flag_bits&1 or (info.external_attr>>16)&0o170000 not in (0,0o100000):
                    raise ReviewError("Duplicate, encrypted or nonregular member.")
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
            if set(old)!=set(new) or not (REQUIRED|{DATA}).issubset(old) or not ROOTS.issubset({p.split("/")[0] for p in old}):
                raise ReviewError("Incomplete or mismatched runtime inventories.")
            if any(sum(r["size"] for r in collection.values())>MAX_TOTAL for collection in (old,new)): raise ReviewError("Runtime exceeds supported size.")
            changed=[name for name in old if old[name]["sha256"]!=new[name]["sha256"]]
            if changed!=[DATA]: raise ReviewError("Unexpected staged runtime changes.")
            base=z.read(ROLLBACK+DATA);candidate=z.read(STAGED+DATA)
            if not candidate.startswith(base) or len(candidate)<=len(base): raise ReviewError("Original custom data not preserved.")
            report=json.loads(z.read(REPORT).decode("utf-8"),object_pairs_hook=_unique)
            if not isinstance(report,dict) or report.get("format")!="naxx-quest-compile-report-v1" or report.get("compilerValidation")!="passed-isolated" or report.get("generationApproved") is not False or report.get("installationApproved") is not False or report.get("nativeValidation")!="pending" or report.get("stagedCustomDataSha256")!=new[DATA]["sha256"]:
                raise ReviewError("Missing matching isolated compiler report.")
            if report.get("baselineRuntimeSha256")!=hash_bytes(json_bytes({name:row["sha256"] for name,row in old.items()})):
                raise ReviewError("Rollback reference differs from compiled baseline.")
            return {"runtimeFiles":len(old),"changedFiles":changed,"installationApproved":False,"nativeValidation":"pending"}
    except ReviewError: raise
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,NotImplementedError,zipfile.BadZipFile,RecursionError):
        raise ReviewError("Unable to verify private test bundle.") from None

def build(target,root,repo,expected,report):
    """Internal publisher called only after successful live compiler checks."""
    target=target_path(target);tmp=None
    try:
        if report.get("installationApproved") is not False or report.get("compilerValidation")!="passed-isolated":
            raise ReviewError("Isolated compiler pass required.")
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix=".nqtest-",suffix=".tmp",delete=False) as stream: tmp=Path(stream.name)
        manifest=[]
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for prefix,source in ((ROLLBACK,repo),(STAGED,root)):
                for name,entry in sorted(expected.items()):
                    runtime_name(name);path=source/name;before=plain(path)
                    if before.st_size>MAX_FILE: raise ReviewError("Oversized runtime file.")
                    wanted=report["stagedCustomDataSha256"] if prefix==STAGED and name==DATA else entry["sha256"]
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
