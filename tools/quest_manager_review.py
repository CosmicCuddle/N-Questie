"""Stage 5 read-only selected quest review. No server or addon writes."""
import re
from collections import defaultdict

from export_world_quests import HEADER, TABLES, parse_row, sql_lines

EXCLUDED = frozenset(range(30000, 30011)) | {30040, 30041} | frozenset(range(66001, 66019))
MAX_ID = 16777215
MAX_BATCH = 100
QUEST_FIELDS = (
    "ID", "LogTitle", "LogDescription", "MinLevel", "QuestLevel", "QuestSortID",
    "AllowableRaces", "Flags", "StartItem", "RewardNextQuest",
) + tuple(f"{prefix}{i}" for prefix, n in (
    ("RequiredNpcOrGo", 4), ("RequiredNpcOrGoCount", 4),
    ("RequiredItemId", 6), ("RequiredItemCount", 6), ("ItemDrop", 4)
) for i in range(1, n + 1))
ADDON_FIELDS = ("ID", "MaxLevel", "AllowableClasses", "PrevQuestID",
                "NextQuestID", "ExclusiveGroup", "ProvidedItemCount", "SpecialFlags")
LINKS = {
    "creature_queststarter": ("starts", "npc"),
    "creature_questender": ("ends", "npc"),
    "gameobject_queststarter": ("starts", "gameobject"),
    "gameobject_questender": ("ends", "gameobject"),
}


class ReviewError(ValueError):
    pass


def parse_ids(value):
    if len(value) > 4096:
        raise ReviewError("Paste up to 100 quest IDs or ranges.")
    ids = set()
    for token in re.split(r"[\s,;]+", value.strip()):
        if not token:
            continue
        match = re.fullmatch(r"([0-9]{1,8})(?:-([0-9]{1,8}))?", token)
        if not match:
            raise ReviewError("Use positive quest IDs or ranges, for example 2001, 1207-1209.")
        lo = int(match[1])
        hi = int(match[2] or match[1])
        if not 1 <= lo <= hi <= MAX_ID or hi - lo + 1 > MAX_BATCH:
            raise ReviewError("Quest ID or range is outside the supported selection.")
        ids.update(range(lo, hi + 1))
        if len(ids) > MAX_BATCH:
            raise ReviewError("Select no more than 100 distinct quests per batch.")
    if not ids:
        raise ReviewError("Enter at least one quest ID.")
    return sorted(ids)


def _int(row, key):
    try:
        return int(row[key])
    except (KeyError, TypeError, ValueError):
        raise ReviewError("Missing or invalid numeric field: " + key) from None


def read_snapshot(path, ids, cancelled=lambda: False):
    """Selected rows only; never execute SQL or extract a ZIP to disk.

    Inherited HeidiSQL tuple dialect only. Missing tables/rows are unknown,
    not deleted or unrestricted. No assumptions about complete snapshots.
    """
    wanted = set(ids) - EXCLUDED
    if not wanted:
        return {}, {}, {}, set()
    quests, addons = {}, {}
    links = defaultdict(lambda: defaultdict(set))
    seen = set()
    active = None
    cols = []
    for line in sql_lines(path):
        if cancelled():
            raise ReviewError("Import cancelled. No data changed.")
        if line.startswith("INSERT INTO "):
            header = HEADER.fullmatch(line.rstrip("\r\n"))
            active = header[1] if header and header[1] in TABLES else None
            if active:
                cols = [s.strip().strip(chr(96)) for s in header[2].split(",")]
                if len(cols) != len(set(cols)):
                    raise ReviewError("Duplicate column in " + active)
                required = QUEST_FIELDS if active == "quest_template" else (
                    ADDON_FIELDS if active == "quest_template_addon" else ("id", "quest"))
                if not set(required).issubset(cols):
                    raise ReviewError("Unsupported or incomplete schema: " + active)
                seen.add(active)
            continue
        if not active or not line.lstrip().startswith("("):
            continue
        # Inherited parser accepts one tuple per line, not general SQL.
        # Parse the selected template rows, and relation rows for filtering.
        if active in ("quest_template", "quest_template_addon") and cols[0] == "ID":
            m = re.match(r"^\s*\((\d+),", line)
            if m and int(m[1]) not in wanted:
                continue
        row = parse_row(line, cols)
        if active in ("quest_template", "quest_template_addon"):
            qid = _int(row, "ID")
            if qid not in wanted:
                continue
            target = quests if active == "quest_template" else addons
            if qid in target:
                raise ReviewError("Duplicate selected record in " + active)
            fields = QUEST_FIELDS if active == "quest_template" else ADDON_FIELDS
            target[qid] = {key: row[key] for key in fields}
        else:
            qid = _int(row, "quest")
            if qid in wanted:
                entry = _int(row, "id")
                if not 1 <= entry <= MAX_ID:
                    raise ReviewError("Relationship ID outside supported range.")
                links[qid][active].add(entry)
        if line.rstrip().endswith(";"):
            active = None
    return quests, addons, links, seen


def preview(ids, quests, addons, links, seen):
    result = []
    for qid in ids:
        if qid in EXCLUDED:
            result.append({"id": qid, "status": "Excluded", "issues": [
                "Protected removed or internal record. Import prohibited."]})
            continue
        if qid not in quests:
            result.append({"id": qid, "status": "Unverified", "issues": [
                "Record not found in selected snapshot. This does not establish deletion."]})
            continue
        row = quests[qid]
        addon = addons.get(qid)
        issues = ["IP, conditions, event, phase and scripted behaviour unverified.",
                  "Entity names, item sources and spawn coordinates not yet collected."]
        objectives = []
        for prefix, count_prefix, n, item in (
            ("RequiredNpcOrGo", "RequiredNpcOrGoCount", 4, False),
            ("RequiredItemId", "RequiredItemCount", 6, True),
        ):
            for slot in range(1, n + 1):
                entry = _int(row, prefix + str(slot))
                count = _int(row, count_prefix + str(slot))
                if entry == count == 0:
                    continue
                if not 1 <= abs(entry) <= MAX_ID or not 1 <= count <= 65535 or (item and entry < 0):
                    issues.append("Invalid objective ID/count in " + prefix + str(slot))
                    continue
                kind = "item" if item else ("gameobject" if entry < 0 else "npc-credit")
                objectives.append({"type": kind, "id": abs(entry), "count": count, "sourceSlot": slot})
        relations = {"starts": [], "ends": []}
        for table, (direction, kind) in LINKS.items():
            if table not in seen:
                issues.append("Relationship table not observed: " + table)
            for entry in sorted(links.get(qid, {}).get(table, ())):
                relations[direction].append({"type": kind, "id": entry})
        if addon is None:
            issues.append("Quest addon row not observed; additional requirements unknown.")
        if not relations["starts"] or not relations["ends"]:
            issues.append("Starter or ender not established; may be item/scripted.")
        result.append({"id": qid, "name": row["LogTitle"], "status": "Review required",
                       "source": row, "addon": addon, "relationships": relations,
                       "objectives": objectives, "issues": issues})
    return result
