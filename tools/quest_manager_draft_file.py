"""Local draft bundles. Not a world export, SQL, or generated addon."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from quest_manager_editor import Drafts, draft, original
from quest_manager_review import MAX_BATCH, ReviewError

MAX_BYTES = 16 * 1024 * 1024
SUFFIX = ".nqdraft.json"
FORMAT = "naxx-quest-draft-v1"

def _encode(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise ReviewError("Unsupported local draft data.") from None

def fingerprint(record):
    # Exact reviewed snapshot, not merely quest ID or editable fields.
    # Changed evidence, or differing import modes, requires a new review.
    original(record)
    return hashlib.sha256(_encode(record)).hexdigest()

def _index(records):
    if not isinstance(records, list) or len(records) > MAX_BATCH:
        raise ReviewError("Unsupported current review batch.")
    result = {}
    for row in records:
        qid = row.get("id")
        if type(qid) is not int or qid in result:
            raise ReviewError("Duplicate or invalid reviewed quest ID.")
        result[qid] = row
    return result

def bundle(records, drafts):
    entries = []
    for qid, row in sorted(_index(records).items()):
        if row.get("status") != "Review required":
            continue
        try:
            candidate = drafts.get(row)
        except ReviewError:
            continue
        if candidate is not None:
            verified = draft(row, candidate["fields"])
            if verified != candidate:
                raise ReviewError("Draft is inconsistent with the current review.")
            entries.append({"id": qid, "sourceSha256": fingerprint(row),
                            "fields": verified["fields"]})
    if not entries or len(entries) != len(drafts):
        raise ReviewError("No matching local drafts to save.")
    return {"format": FORMAT, "drafts": entries}

def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReviewError("Duplicate key in draft file.")
        result[key] = value
    return result

def restore(records, data):
    current = _index(records)
    if (not isinstance(data, dict) or set(data) != {"format", "drafts"}
            or data["format"] != FORMAT or not isinstance(data["drafts"], list)
            or not 1 <= len(data["drafts"]) <= MAX_BATCH):
        raise ReviewError("Unsupported local draft format.")
    restored, seen = Drafts(), set()
    for entry in data["drafts"]:
        if (not isinstance(entry, dict) or set(entry) != {"id", "sourceSha256", "fields"}
                or type(entry["id"]) is not int or entry["id"] in seen
                or not isinstance(entry["fields"], dict)
                or not isinstance(entry["sourceSha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["sourceSha256"])):
            raise ReviewError("Malformed or duplicate local draft entry.")
        qid = entry["id"]
        seen.add(qid)
        row = current.get(qid)
        if row is None or row.get("status") != "Review required":
            raise ReviewError(f"Quest {qid} must be imported and reviewed before opening its draft.")
        if fingerprint(row) != entry["sourceSha256"]:
            raise ReviewError(f"Quest {qid} source evidence has changed. Draft not opened; review manually.")
        if restored.put(row, entry["fields"]) is None:
            raise ReviewError("Draft entry has no changes.")
    # All-or-nothing: caller replaces its existing drafts only on success.
    return restored

def save(path, records, drafts):
    target = Path(path)
    if not target.name.lower().endswith(SUFFIX):
        raise ReviewError("Choose a .nqdraft.json file.")
    payload = _encode(bundle(records, drafts))
    if len(payload) > MAX_BYTES:
        raise ReviewError("Draft file too large. Use a smaller batch.")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".nqdraft-",
                                         suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        # Atomic publication without overwriting any existing path. If the
        # filesystem cannot create a hard link, fail closed; no unsafe fallback.
        os.link(tmp, target)
    except FileExistsError:
        raise ReviewError("Draft file already exists. Choose a new filename.") from None
    except OSError:
        raise ReviewError("Unable to save a new draft file on this filesystem.") from None
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

def load(path, records):
    target = Path(path)
    if not target.name.lower().endswith(SUFFIX):
        raise ReviewError("Choose a .nqdraft.json file.")
    try:
        with target.open("rb") as stream:
            payload = stream.read(MAX_BYTES + 1)
        if not payload or len(payload) > MAX_BYTES:
            raise ReviewError("Invalid or oversized draft file.")
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
    except ReviewError:
        raise
    except (OSError, ValueError, UnicodeError, RecursionError):
        raise ReviewError("Unable to read local draft file.") from None
    return restore(records, data)
