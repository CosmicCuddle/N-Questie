"""Exact local review binding, not a signature or production approval.
Only authorises isolated compiler staging; no Lua execution or installation.
"""
import hashlib
import json
from pathlib import Path
import zipfile
from quest_manager_addon_backup import plain, MAX_TOTAL
from quest_manager_backup import publish
from quest_manager_draft_file import _unique
from quest_manager_editor import Drafts
from quest_manager_master import load
from quest_manager_ordinary import generate
from quest_manager_package import verify, hash_bytes, json_bytes, CANDIDATE, REPORT, MANIFEST
from quest_manager_review import ReviewError, MAX_ID

FORMAT="naxx-quest-stage-approval-v1"
SUFFIX=".nqapproval.json"
SCOPE="isolated-compiler-staging-only"
MAX_RECEIPT=1024*1024

def archive_hash(path):
    before=plain(path)
    if before.st_size>MAX_TOTAL+32*1024*1024:
        raise ReviewError("Oversized review archive.")
    digest=hashlib.sha256();count=0
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            count+=len(block)
            if count>before.st_size:
                raise ReviewError("Review archive changed.")
            digest.update(block)
    after=plain(path)
    if count!=before.st_size or after.st_size!=count or after.st_mtime_ns!=before.st_mtime_ns:
        raise ReviewError("Review archive changed.")
    return digest.hexdigest()

def inspect(master_path, package_path, evidence_path):
    """Rebuild candidate from immutable master evidence, never trust ZIP Lua."""
    try:
        package=Path(package_path)
        before=archive_hash(package)
        verify(package)
        with zipfile.ZipFile(package) as z:
            manifest=z.read(MANIFEST)
            candidate=z.read(CANDIDATE)
            report=json.loads(z.read(REPORT).decode("utf-8"),object_pairs_hook=_unique)
        if archive_hash(package)!=before:
            raise ReviewError("Review archive changed during verification.")
        doc,raw=load(master_path)
        selected=report.get("records")
        if not isinstance(selected,list) or not 1<=len(selected)<=100:
            raise ReviewError("Invalid review selection.")
        by_id={r["id"]:r for r in doc["records"]}
        rows=[];seen=set()
        for record in selected:
            qid=record["id"]
            if type(qid) is not int or not 1<=qid<=MAX_ID or qid in seen or qid not in by_id:
                raise ReviewError("Review selection differs from master.")
            seen.add(qid)
            entry=by_id[qid]
            if entry["proposedOverrides"] or entry["approvedOverrides"] or record["sourceSha256"]!=entry["sourceSha256"]:
                raise ReviewError("Ordinary staging requires exact unmodified master evidence.")
            rows.append(entry["sourceReview"])
        lua,expected=generate(rows,Drafts(),evidence_path)
        expected["packageStatus"]="review-only; baseline unchanged; generated Lua inactive"
        expected["compilerValidation"]="not run on these selected records"
        if report!=expected or candidate!=lua.encode("ascii"):
            raise ReviewError("Candidate or report differs from regenerated master and index evidence.")
        return {"format":FORMAT,"scope":SCOPE,"masterRevision":doc["revision"],
                "masterSha256":doc["sha256"],"masterFileSha256":hash_bytes(raw),
                "reviewZipSha256":before,"manifestSha256":hash_bytes(manifest),
                "candidateSha256":hash_bytes(candidate),"evidenceSha256":expected["evidenceSha256"],
                "records":[{"id":r["id"],"sourceSha256":by_id[r["id"]]["sourceSha256"],
                            "title":r["source"]["LogTitle"]} for r in rows],
                "generationApproved":False,"installationApproved":False,
                "compilerValidation":"pending","nativeValidation":"pending"}
    except ReviewError:
        raise
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,zipfile.BadZipFile,RecursionError):
        raise ReviewError("Unable to bind exact private master and review package.") from None

def save(path,master_path,package_path,evidence_path,*,confirmed_binding):
    target=Path(path)
    if not target.name.lower().endswith(SUFFIX) or any(p.casefold() in ("addons","wtf") for p in target.resolve().parts):
        raise ReviewError("Choose a new private approval receipt outside AddOns and WTF.")
    binding=inspect(master_path,package_path,evidence_path)
    if confirmed_binding!=binding:
        raise ReviewError("Review changed since confirmation; inspect again.")
    data=json_bytes({"binding":binding,"localConfirmation":SCOPE})
    if len(data)>MAX_RECEIPT:
        raise ReviewError("Approval receipt exceeds size limit.")
    publish(target,data)
    return binding

def verify_receipt(path,master_path,package_path,evidence_path):
    try:
        with Path(path).open("rb") as stream:
            raw=stream.read(MAX_RECEIPT+1)
        if not raw or len(raw)>MAX_RECEIPT:
            raise ReviewError("Invalid receipt size.")
        doc=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique)
        binding=inspect(master_path,package_path,evidence_path)
        if doc!={"binding":binding,"localConfirmation":SCOPE}:
            raise ReviewError("Receipt does not match the current exact review.")
        return binding
    except ReviewError:
        raise
    except (OSError,ValueError,TypeError,RecursionError):
        raise ReviewError("Unable to read staging receipt.") from None
