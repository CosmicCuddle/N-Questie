"""Validated local quest text drafts; no SQL or addon writes."""
import copy
from quest_manager_review import EXCLUDED, MAX_ID, ReviewError

FIELDS = ("LogTitle", "LogDescription")

def original(record):
    qid = record.get("id")
    source = record.get("source")
    if (type(qid) is not int or not 1 <= qid <= MAX_ID or qid in EXCLUDED
            or record.get("status") != "Review required" or not isinstance(source, dict)
            or str(source.get("ID")) != str(qid)
            or any(not isinstance(source.get(f), str) for f in FIELDS)):
        raise ReviewError("Only reviewed, non-protected quest records can be edited.")
    return {f: source[f] for f in FIELDS}

def draft(record, fields):
    source = original(record)
    if set(fields) != set(FIELDS):
        raise ReviewError("Only quest title and log description are editable in this slice.")
    for field in FIELDS:
        value = fields[field]
        if not isinstance(value, str) or (field == "LogTitle" and not value.strip()):
            raise ReviewError("Enter valid quest text in " + field + ".")
        if any(ord(c) < 32 and ord(c) not in (9, 10, 13) for c in value):
            raise ReviewError("Unsupported control character in " + field + ".")
        try:
            size = len(value.encode("utf-8"))
        except UnicodeError:
            raise ReviewError("Invalid text encoding.") from None
        if size > (1024 if field == "LogTitle" else 65535):
            raise ReviewError("Text too long in " + field + ".")
    changes = {f: {"before": source[f], "after": fields[f]} for f in FIELDS if source[f] != fields[f]}
    if not changes:
        return None
    return {"id": record["id"], "status": "Local draft - not applied",
            "fields": dict(fields), "changes": changes, "eligibility": "unverified",
            "generationApproved": False}

class Drafts:
    def __init__(self):
        self._drafts = {}

    def get(self, record):
        original(record)
        return copy.deepcopy(self._drafts.get(record["id"]))

    def put(self, record, fields):
        candidate = draft(record, fields)
        if candidate is None:
            self._drafts.pop(record["id"], None)
        else:
            self._drafts[record["id"]] = candidate
        return copy.deepcopy(candidate)

    def discard(self, record):
        original(record)
        self._drafts.pop(record["id"], None)

    def clear(self):
        self._drafts.clear()

    def __len__(self):
        return len(self._drafts)
