"""Private review proposals for existing quests. No runtime registration.
An exclusion is a request, not a deletion or a dynamic progression rule.
"""
from pathlib import Path
import json
from quest_manager_draft_file import _unique
from quest_manager_master import load
from quest_manager_effective_titles import read_index
from quest_manager_generate import lua_title
from quest_manager_ordinary import PROTECTED
from quest_manager_review import EXCLUDED, MAX_BATCH, MAX_ID, ReviewError
from quest_manager_backup import publish
from quest_manager_package import json_bytes, hash_bytes

SUFFIX=".nqcorrection.json"

def prepare(master,evidence,ids,*,mode="title",reason=""):
    if mode not in ("title","source-title","exclusion") or not 1<=len(ids)<=MAX_BATCH or len(set(ids))!=len(ids) or any(type(q) is not int or not 1<=q<=MAX_ID for q in ids):
        raise ReviewError("Select 1–100 existing quest IDs and one review operation.")
    if not isinstance(reason,str) or not reason.strip() or len(reason.encode("utf-8"))>2048 or any(ord(c)<32 for c in reason):
        raise ReviewError("Enter a brief explicit reason for this proposal.")
    doc,raw=load(master)
    names,hidden,digest,structure=read_index(evidence,structure=True,include_absent=True)
    indexed={r["id"]:r for r in doc["records"]}
    result=[]
    for qid in sorted(ids):
        if qid in PROTECTED or qid in EXCLUDED or qid in hidden or qid not in names or qid not in indexed:
            raise ReviewError(f"Quest {qid} is protected, hidden, missing or not reviewed in this master.")
        entry=indexed[qid];source=entry["sourceReview"]["source"];before=source["LogTitle"]
        if mode!="source-title" and names[qid]!=before: raise ReviewError(f"Quest {qid} effective title differs from reviewed source.")
        lua_title(before)
        changes=entry["proposedOverrides"]
        if entry["approvedOverrides"]: raise ReviewError("Established overrides require dedicated review.")
        if mode=="title":
            if set(changes)!={"LogTitle"} or changes["LogTitle"]["before"]!=before:
                raise ReviewError("Only an exact title-only draft is supported in this correction path.")
            after=changes["LogTitle"]["after"];lua_title(after)
            operation={"field":"name","expected":before,"replacement":after}
        elif mode=="source-title":
            if changes or entry["sourceReview"].get("status")!="Review required":
                raise ReviewError("Database title correction requires an unmodified verified source review.")
            expected=names[qid]
            lua_title(expected)
            if expected==before:
                raise ReviewError("Database title already matches compiled Questie.")
            operation={"field":"name","expected":expected,"replacement":before}
        else:
            if changes: raise ReviewError("Exclude separately from pending edits.")
            operation={"field":"staticVisibility","expected":"present and not statically hidden","replacement":"proposed exclusion"}
        result.append({"id":qid,"title":before,"sourceSha256":entry["sourceSha256"],
                       "effectiveStructure":list(structure[qid]),"operation":operation})
    return {"format":"naxx-existing-quest-correction-review-v1","mode":mode,"reason":reason.strip(),
            "masterRevision":doc["revision"],"masterSha256":doc["sha256"],"masterFileSha256":hash_bytes(raw),
            "evidenceSha256":digest,"records":result,"status":"pending review",
            "generationApproved":False,"installationApproved":False,
            "limitations":"No runtime change, eligibility decision or deletion. Dedicated correction overlap and native behaviour require further verification."}

def save(path,master,evidence,ids,*,mode,reason,expected):
    target=Path(path)
    if not target.name.lower().endswith(SUFFIX) or any(p.casefold() in ("addons","wtf") for p in target.resolve().parts):
        raise ReviewError("Choose a new private correction proposal outside AddOns and WTF.")
    proposal=prepare(master,evidence,ids,mode=mode,reason=reason)
    if proposal!=expected: raise ReviewError("Source or evidence changed since review; inspect again.")
    publish(target,json_bytes(proposal))
    return proposal

def verify_saved(path,master,evidence):
    """Recompute from trusted reviewed inputs rather than execute saved content."""
    try:
        with Path(path).open("rb") as stream: raw=stream.read(8*1024*1024+1)
        if not raw or len(raw)>8*1024*1024: raise ReviewError("Invalid correction proposal size.")
        doc=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique)
        ids=[r["id"] for r in doc["records"]]
        expected=prepare(master,evidence,ids,mode=doc["mode"],reason=doc["reason"])
        if doc!=expected: raise ReviewError("Saved correction proposal differs from exact reviewed inputs.")
        return expected,hash_bytes(raw)
    except ReviewError: raise
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError):
        raise ReviewError("Unable to verify private correction proposal.") from None
