"""Private, versioned master review register (NQ122/124/126/132/134/164).
Only pending evidence and proposed overrides. Never approves or generates runtime data.
"""
import hashlib
import json
import copy
from pathlib import Path
from quest_manager_review import EXCLUDED, MAX_ID, MAX_BATCH, ReviewError
from quest_manager_editor import original, draft
from quest_manager_draft_file import _encode, _unique, fingerprint
from quest_manager_backup import publish

FORMAT = "naxx-quest-master-v1"
SUFFIX = ".nqmaster.json"
MAX_BYTES = 128 * 1024 * 1024
MAX_RECORDS = 20000
REVIEW_KEYS = {"id", "name", "status", "source", "addon", "relationships", "objectives",
               "issues", "dependencies", "lootEvidence", "conditionEvidence", "mapEvidence", "chainEvidence"}

def entry(row, fields=None):
    if not isinstance(row, dict) or not set(row).issubset(REVIEW_KEYS):
        raise ReviewError("Unsupported master review record.")
    values = original(row)
    # Validate ID/count pairs even when no override is proposed.
    draft(row, values)
    candidate = draft(row, fields) if fields is not None else None
    return {"id": row["id"], "sourceSha256": fingerprint(row),
            "sourceReview": copy.deepcopy(row),
            "proposedOverrides": candidate["changes"] if candidate else {},
            "approvedOverrides": {}, "status": "pendingVerification",
            "progression": {"status": "unknown"}, "integrationRevision": None,
            "acceptanceEvidence": None}

def typed_entities(records):
    entities = {}
    for record in records:
        for entity in record["sourceReview"].get("dependencies", []):
            kind, eid = entity.get("type"), entity.get("id")
            if kind not in ("npc", "item", "gameobject") or type(eid) is not int or not 1 <= eid <= MAX_ID:
                raise ReviewError("Invalid typed master dependency.")
            if not isinstance(entity.get("template"), dict):
                continue
            key = f"{kind}:{eid}"
            value = entity["template"]
            if key in entities and entities[key] != value:
                raise ReviewError(f"Conflicting source templates for {key}; review required.")
            entities[key] = value
    return entities

def checksum(value):
    return hashlib.sha256(_encode(value)).hexdigest()

def validate(doc):
    if (not isinstance(doc, dict) or set(doc) != {"format", "revision", "parentSha256", "records", "entities", "sha256"}
            or doc["format"] != FORMAT or type(doc["revision"]) is not int or doc["revision"] < 1
            or not isinstance(doc["records"], list) or not 1 <= len(doc["records"]) <= MAX_RECORDS):
        raise ReviewError("Unsupported master schema.")
    parent = doc["parentSha256"]
    if (doc["revision"] == 1 and parent is not None) or (doc["revision"] > 1 and
            (not isinstance(parent, str) or len(parent) != 64 or any(c not in "0123456789abcdef" for c in parent))):
        raise ReviewError("Invalid master revision ancestry.")
    if checksum({k: v for k, v in doc.items() if k != "sha256"}) != doc["sha256"]:
        raise ReviewError("Master integrity check failed.")
    previous = 0
    for record in doc["records"]:
        if not isinstance(record, dict) or not isinstance(record.get("sourceReview"), dict):
            raise ReviewError("Malformed master record.")
        row = record["sourceReview"]
        fields = original(row)
        overrides = record.get("proposedOverrides")
        if not isinstance(overrides, dict):
            raise ReviewError("Invalid master overrides.")
        for key, change in overrides.items():
            if key not in fields or not isinstance(change, dict) or set(change) != {"before", "after"} or change["before"] != fields[key]:
                raise ReviewError("Master override conflicts with original source.")
            fields[key] = change["after"]
        expected = entry(row, fields)
        if record != expected or record["id"] <= previous:
            raise ReviewError("Inconsistent, duplicate or protected master record.")
        previous = record["id"]
    if doc["entities"] != typed_entities(doc["records"]):
        raise ReviewError("Master typed entity index does not match reviewed evidence.")
    return doc

def load(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES+1)
        if not raw or len(raw) > MAX_BYTES:
            raise ReviewError("Empty or oversized master.")
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        return validate(doc), raw
    except ReviewError:
        raise
    except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError):
        raise ReviewError("Unable to read a valid private master file.") from None

def prepare(records, drafts, prior=None, *, expected_parent=None):
    if prior is not None:
        validate(prior)
    if expected_parent is not None and (prior is None or prior["sha256"] != expected_parent):
        raise ReviewError("Selected parent revision differs from the opened master. Reopen it before editing.")
    combined = {r["id"]: copy.deepcopy(r) for r in prior["records"]} if prior else {}
    seen, changed = set(), False
    for row in records:
        if row["status"] != "Review required":
            continue
        candidate = drafts.get(row)
        current = entry(row, candidate["fields"] if candidate else None)
        qid = current["id"]
        if qid in seen:
            raise ReviewError("Duplicate quest in selected master batch.")
        seen.add(qid)
        old = combined.get(qid)
        if old is not None and old != current:
            if expected_parent is None or old["sourceSha256"] != current["sourceSha256"] or old["sourceReview"] != current["sourceReview"]:
                raise ReviewError(f"Quest {qid} conflicts with previous master; reopen matching revision or review changed source separately.")
            # Only pending proposed overrides can change in this schema.
            # Original evidence and protected status remain immutable.
            if any(old[k] != current[k] for k in old if k != "proposedOverrides"):
                raise ReviewError("Only pending field overrides can be revised.")
        changed = changed or old != current
        combined[qid] = current
    if not seen or len(combined) > MAX_RECORDS:
        raise ReviewError("No reviewable records or master size limit exceeded.")
    if prior is not None and not changed:
        raise ReviewError("No master changes; existing revision preserved.")
    rows = [combined[k] for k in sorted(combined)]
    doc = {"format": FORMAT, "revision": prior["revision"]+1 if prior else 1,
           "parentSha256": prior["sha256"] if prior else None, "records": rows,
           "entities": typed_entities(rows)}
    doc["sha256"] = checksum(doc)
    return validate(doc)

def save(path, records, drafts, previous=None, *, expected_parent=None):
    target = Path(path)
    if not target.name.lower().endswith(SUFFIX) or target.exists():
        raise ReviewError("Choose a new .nqmaster.json filename.")
    prior, raw = load(previous) if previous else (None, None)
    doc = prepare(records, drafts, prior, expected_parent=expected_parent)
    payload = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ReviewError("Master exceeds supported size.")
    if raw is not None:
        # Previous revision stays intact; an additional recovery copy must
        # succeed before publishing the new revision. No overwriting.
        backup = target.with_name(target.name + ".previous.nqmaster.json")
        publish(backup, raw)
    publish(target, payload)
    return doc

def select_with_revision(path, ids):
    doc, _ = load(path)
    if not 1 <= len(ids) <= MAX_BATCH:
        raise ReviewError("Select up to 100 master quest IDs.")
    from quest_manager_editor import Drafts
    rows, drafts = [], Drafts()
    by_id = {r["id"]: r for r in doc["records"]}
    for qid in ids:
        if qid not in by_id:
            raise ReviewError(f"Quest {qid} is not in this master revision.")
        record = by_id[qid]
        row = copy.deepcopy(record["sourceReview"])
        rows.append(row)
        fields = original(row)
        fields.update({k: v["after"] for k,v in record["proposedOverrides"].items()})
        drafts.put(row, fields)
    return rows, drafts, doc["revision"], doc["sha256"]

def select(path, ids):
    return select_with_revision(path, ids)[:3]
