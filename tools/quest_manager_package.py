"""Offline review ZIP. Baseline is unchanged; candidates stay outside its TOC.
This is NOT an installable generated update or a compiler approval.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile
from quest_manager_addon_backup import inventory, destinations, plain, relative_name, MAX_FILE, MAX_FILES, MAX_TOTAL, REQUIRED
from quest_manager_draft_file import _unique
from quest_manager_ordinary import generate
from quest_manager_review import ReviewError

FORMAT = "naxx-quest-review-package-v1"
SUFFIX = ".nqreview.zip"
PREFIX = "baseline/Questie-335/"
MANIFEST = "manifest.json"
CANDIDATE = "review/ordinary.nqordinary.lua"
REPORT = "review/validation.json"
NOTICE = "READ-ME.txt"
ROOTS = {"Compat","Database","Icons","Libs","Localization","Modules"}
EXTRA = {CANDIDATE, REPORT, NOTICE}
EXTENSIONS = {".lua",".csv",".blp",".xml",".md",".txt",".tga",".toc",".textile"}
MAX_META = 8*1024*1024

def baseline_inventory(root):
    files = inventory(root)
    for name in files:
        path = Path(name)
        if name not in REQUIRED and (len(path.parts)<2 or path.parts[0] not in ROOTS or path.suffix.lower() not in EXTENSIONS):
            raise ReviewError("Unexpected file outside the supported addon package layout. No files silently omitted.")
    required = {"Compat/NQuestieCustomQuestData.lua","Compat/NQuestieCustomQuestLoader.lua"}
    if not required.issubset(files) or not ROOTS.issubset({name.split("/")[0] for name in files}):
        raise ReviewError("Choose a complete trusted N-Questie 3.3.5a baseline folder.")
    if files["Questie-335.toc"] > 1024*1024:
        raise ReviewError("Unsupported TOC size.")
    toc = (root/"Questie-335.toc").read_text(encoding="utf-8-sig")
    if not re.search(r"(?m)^## Interface: 30300\s*$",toc) or any(x.replace("/",chr(92)) not in toc for x in required):
        raise ReviewError("Baseline TOC is not the supported 335 custom loader layout.")
    return files

def hash_bytes(value):
    return hashlib.sha256(value).hexdigest()

def json_bytes(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=True,indent=2,allow_nan=False).encode("ascii")

def member_name(name):
    relative_name(name)
    if name in EXTRA or name == MANIFEST:
        return
    if not name.startswith(PREFIX):
        raise ReviewError("Unexpected package member.")
    rel = name[len(PREFIX):]
    path = relative_name(rel)
    if rel not in REQUIRED and (len(path.parts)<2 or path.parts[0] not in ROOTS or path.suffix.lower() not in EXTENSIONS):
        raise ReviewError("Unexpected baseline package member.")

def verify(path):
    """Verify member inventory, SHA256 and status; never extract or run Lua."""
    try:
        if Path(path).stat().st_size > MAX_TOTAL+32*1024*1024:
            raise ReviewError("Oversized review ZIP.")
        with zipfile.ZipFile(path) as z:
            entries = z.infolist()
            if not 1 <= len(entries) <= MAX_FILES+4:
                raise ReviewError("Invalid package file count.")
            found, folded, total = {},set(),0
            for info in entries:
                name = info.filename
                member_name(name)
                if name.casefold() in folded or info.is_dir() or info.flag_bits & 1 or (info.external_attr >> 16) & 0o170000 not in (0,0o100000):
                    raise ReviewError("Duplicate, encrypted or nonregular package member.")
                limit = MAX_FILE if name.startswith(PREFIX) else MAX_META
                total += info.file_size
                if info.file_size>limit or total>MAX_TOTAL+3*MAX_META:
                    raise ReviewError("Oversized package member.")
                found[name]=info
                folded.add(name.casefold())
            if not (EXTRA|{MANIFEST}|{PREFIX+x for x in REQUIRED}).issubset(found):
                raise ReviewError("Missing package member.")
            doc=json.loads(z.read(MANIFEST).decode("utf-8"),object_pairs_hook=_unique)
            if (not isinstance(doc,dict) or set(doc)!={"format","status","generationApproved","files"} or
                    doc["format"]!=FORMAT or doc["status"]!="review-only" or doc["generationApproved"] is not False or
                    not isinstance(doc["files"],list)):
                raise ReviewError("Unsupported review manifest.")
            indexed={}
            for row in doc["files"]:
                if not isinstance(row,dict) or set(row)!={"path","size","sha256"}:
                    raise ReviewError("Malformed manifest member.")
                name=row["path"]
                if not isinstance(name,str) or name in indexed or name==MANIFEST or name not in found or type(row["size"]) is not int or row["size"]!=found[name].file_size or not isinstance(row["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",row["sha256"]):
                    raise ReviewError("Manifest mismatch.")
                indexed[name]=row
            if set(indexed)!=set(found)-{MANIFEST}:
                raise ReviewError("Manifest inventory mismatch.")
            for name,row in indexed.items():
                digest=hashlib.sha256();count=0
                with z.open(name) as stream:
                    for block in iter(lambda:stream.read(1024*1024),b""):
                        count+=len(block)
                        if count>row["size"]:
                            raise ReviewError("Package member expanded beyond declared size.")
                        digest.update(block)
                if count!=row["size"] or digest.hexdigest()!=row["sha256"]:
                    raise ReviewError("Package integrity check failed.")
            report=json.loads(z.read(REPORT).decode("utf-8"),object_pairs_hook=_unique)
            if not isinstance(report,dict) or report.get("generationApproved") is not False:
                raise ReviewError("Invalid review-only report.")
            return {"files":len(indexed),"baselineFiles":sum(name.startswith(PREFIX) for name in indexed),"generationApproved":False}
    except ReviewError:
        raise
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,NotImplementedError,zipfile.BadZipFile,UnicodeError,RecursionError):
        raise ReviewError("Unable to verify review ZIP.") from None

def build(source,target,records,drafts,evidence):
    tmp=None
    try:
        source,target=destinations(source,target)
        if not target.name.lower().endswith(SUFFIX):
            raise ReviewError("Choose a new .nqreview.zip file.")
        if any(p.casefold() in ("addons","wtf") for p in source.parts):
            raise ReviewError("Choose an offline addon copy outside AddOns and WTF.")
        files=baseline_inventory(source)
        candidate,report=generate(records,drafts,evidence)
        report["packageStatus"]="review-only; baseline unchanged; generated Lua inactive"
        report["compilerValidation"]="not run on these selected records"
        notice=("PRIVATE OFFLINE REVIEW ONLY. DO NOT INSTALL.\n"
                "baseline/ contains the unchanged selected addon as a recovery reference.\n"
                "review/ contains inactive proposed data, not loaded by any TOC.\n"
                "No actual compiler, native gameplay, eligibility or map acceptance is asserted.\n"
                "Keep the original addon, master and SavedVariables backups. Never overwrite them.\n"
                "Checksums detect corruption, not malicious replacement or authentic provenance.\n")
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix=".nqreview-",suffix=".tmp",delete=False) as stream:
            tmp=Path(stream.name)
        manifest=[]
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for name,size in sorted(files.items()):
                path=source/name
                before=plain(path)
                if before.st_size!=size:
                    raise ReviewError("Baseline changed during assembly.")
                digest=hashlib.sha256();count=0
                member=PREFIX+name
                with path.open("rb") as inp,z.open(member,"w") as out:
                    for block in iter(lambda:inp.read(1024*1024),b""):
                        count+=len(block)
                        if count>size:
                            raise ReviewError("Baseline grew during assembly.")
                        digest.update(block);out.write(block)
                after=plain(path)
                if count!=size or before.st_mtime_ns!=after.st_mtime_ns or after.st_size!=size:
                    raise ReviewError("Baseline changed during assembly.")
                manifest.append({"path":member,"size":size,"sha256":digest.hexdigest()})
            if baseline_inventory(source)!=files:
                raise ReviewError("Baseline inventory changed during assembly.")
            for name,data in ((CANDIDATE,candidate.encode("ascii")),(REPORT,json_bytes(report)),(NOTICE,notice.encode("ascii"))):
                if len(data)>MAX_META:
                    raise ReviewError("Review metadata exceeds size limit.")
                z.writestr(name,data)
                manifest.append({"path":name,"size":len(data),"sha256":hash_bytes(data)})
            z.writestr(MANIFEST,json_bytes({"format":FORMAT,"status":"review-only","generationApproved":False,"files":manifest}))
        result=verify(tmp)
        with tmp.open("rb+") as stream:
            os.fsync(stream.fileno())
        os.link(tmp,target)
        return result
    except ReviewError:
        raise
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,UnicodeError):
        raise ReviewError("Unable to publish a new verified review ZIP. Existing files unchanged.") from None
    finally:
        if tmp is not None:
            try: tmp.unlink(missing_ok=True)
            except OSError: pass
