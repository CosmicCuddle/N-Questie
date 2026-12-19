"""Validated local quest text and objective drafts; no SQL or addon writes."""
import copy
import re
from quest_manager_review import EXCLUDED, MAX_ID, ReviewError

TEXT_FIELDS = ("LogTitle", "LogDescription")
SLOTS = tuple((kind, prefix + str(i), counts + str(i))
              for kind, prefix, counts, total in (
                  ("entity", "RequiredNpcOrGo", "RequiredNpcOrGoCount", 4),
                  ("item", "RequiredItemId", "RequiredItemCount", 6))
              for i in range(1, total + 1))
FIELDS = TEXT_FIELDS + tuple(f for _, entry, count in SLOTS for f in (entry, count))

def numeric(value, field):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,10}", value):
        return int(value)
    raise ReviewError("Enter a whole number in " + field + ".")

def original(record):
    qid = record.get("id")
    source = record.get("source")
    if (type(qid) is not int or not 1 <= qid <= MAX_ID or qid in EXCLUDED
            or record.get("status") != "Review required" or not isinstance(source, dict)
            or str(source.get("ID")) != str(qid)
            or any(not isinstance(source.get(f), str) for f in TEXT_FIELDS)
            or any(f not in source for f in FIELDS)):
        raise ReviewError("Only reviewed, non-protected quest records can be edited.")
    return {f: source[f] if f in TEXT_FIELDS else numeric(source[f], f) for f in FIELDS}

def draft(record, fields):
    source = original(record)
    if set(fields) != set(FIELDS):
        raise ReviewError("Only listed quest text and objective slots are editable.")
    for field in TEXT_FIELDS:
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
    normalized = {f: fields[f] for f in TEXT_FIELDS}
    objectives = []
    for kind, entry_field, count_field in SLOTS:
        entry = numeric(fields[entry_field], entry_field)
        count = numeric(fields[count_field], count_field)
        if (not -MAX_ID <= entry <= MAX_ID or (kind == "item" and entry < 0)
                or not 0 <= count <= 65535 or (entry == 0) != (count == 0)):
            raise ReviewError("Invalid ID/count pair in " + entry_field + ". Use 0 / 0 for unused slots.")
        normalized[entry_field], normalized[count_field] = entry, count
        if entry:
            objectives.append({"type": "item" if kind == "item" else
                               "gameobject" if entry < 0 else "npc-credit",
                               "id": abs(entry), "count": count,
                               "sourceSlot": int(entry_field[-1])})
    changes = {f: {"before": source[f], "after": normalized[f]}
               for f in FIELDS if source[f] != normalized[f]}
    if not changes:
        return None
    changed_objectives = any(f not in TEXT_FIELDS for f in changes)
    return {"id": record["id"], "status": "Local draft - not applied",
            "fields": normalized, "changes": changes, "proposedObjectives": objectives,
            "objectiveEvidence": ("Stale - revalidate dependencies, loot, maps and scripts"
                                  if changed_objectives else "Original evidence retained; unverified"),
            "eligibility": "unverified", "generationApproved": False}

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
