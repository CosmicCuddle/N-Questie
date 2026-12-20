"""Bounded, read-only dependency collection for selected direct world imports.

Raw spawn evidence only. No assumed active spawn, kill semantics or map pin.
"""
import math
from collections import defaultdict
from quest_manager_review import MAX_ID, ReviewError
from quest_manager_loot import discover, TABLES as LOOT_TABLES

TABLES = frozenset(("creature_template", "creature", "gameobject_template",
                    "gameobject", "item_template")) | LOOT_TABLES
MAX_ENTITIES = 1000
MAX_ROWS = 2000
# Pinned core a7e2b9a, data/sql/base/db_world/{creature,item}_template.sql.
# Collect only the metadata required by the existing custom source loader.
# The separate loot-owner query retains its original narrow schema.
NPC_FIELDS = ("entry", "name", "lootid", "minlevel", "maxlevel", "rank", "faction", "npcflag")
ITEM_FIELDS = ("entry", "name", "startquest", "class", "subclass")
SPAWN_FIELDS = ("guid", "map", "zoneId", "areaId", "position_x", "position_y", "position_z",
                "orientation", "phaseMask", "spawnMask")


def collect(records, query):
    """Attach typed dependencies to the in-memory preview only."""
    requested = {"npc": set(), "gameobject": set(), "item": set()}
    per_quest = defaultdict(set)
    active = {r["id"]: r for r in records if r["status"] == "Review required"}

    def add(qid, kind, entry):
        if not 1 <= entry <= MAX_ID:
            raise ReviewError("Invalid dependency ID; review source fields.")
        requested[kind].add(entry)
        per_quest[qid].add((kind, entry))
        if sum(map(len, requested.values())) > MAX_ENTITIES:
            raise ReviewError("Too many distinct supporting entities. Select fewer quests.")

    def select(table, fields, keys, ids):
        if not ids:
            return []
        params = tuple(sorted(ids)) * len(keys)
        placeholders = ",".join(["%s"] * len(ids))
        # All identifiers are fixed internal constants. IDs are bound.
        columns = ",".join(chr(96) + f + chr(96) for f in fields)
        where = " OR ".join(f"{key} IN ({placeholders})" for key in keys)
        rows = query(f"SELECT {columns} FROM {table} WHERE ({where}) LIMIT {MAX_ROWS+1}", params)
        if any(set(r) != set(fields) for r in rows):
            raise ReviewError("Installed dependency schema differs from the supported world schema.")
        return rows

    for qid, record in active.items():
        for links in record["relationships"].values():
            for link in links:
                add(qid, link["type"], link["id"])
        for objective in record["objectives"]:
            kind = "npc" if objective["type"] == "npc-credit" else objective["type"]
            add(qid, kind, objective["id"])
        source = record["source"]
        for field in ("StartItem", *(f"ItemDrop{i}" for i in range(1, 5))):
            entry = int(source[field])
            if entry:
                add(qid, "item", entry)

    # Item-started quest is distinct from the item provided on acceptance.
    item_fields = ("entry", "name", "startquest")
    for row in select("item_template", item_fields, ("startquest",), active):
        qid, entry = int(row["startquest"]), int(row["entry"])
        if qid not in active:
            raise ReviewError("Unexpected item-start quest outside selection.")
        add(qid, "item", entry)
        link = {"type": "item", "id": entry}
        if link not in active[qid]["relationships"]["starts"]:
            active[qid]["relationships"]["starts"].append(link)

    loot_items = defaultdict(set)
    for qid, record in active.items():
        for obj in record["objectives"]:
            if obj["type"] == "item":
                loot_items[qid].add(obj["id"])
        for link in record["relationships"]["starts"]:
            if link["type"] == "item":
                loot_items[qid].add(link["id"])
        for field in (f"ItemDrop{i}" for i in range(1, 5)):
            entry = int(record["source"][field])
            if entry:
                loot_items[qid].add(entry)
    loot = discover({i for ids in loot_items.values() for i in ids}, query)
    for qid, ids in loot_items.items():
        record = active[qid]
        record["lootEvidence"] = []
        for item in sorted(ids):
            candidates = loot[item]
            record["lootEvidence"].append({"item": item, "candidates": candidates,
                                           "status": "Review required" if candidates else "Unverified"})
            for candidate in candidates:
                owner = candidate["owner"]
                if owner:
                    add(qid, owner["type"], owner["id"])

    entities = {}
    for kind, table, fields in (
        ("npc", "creature_template", NPC_FIELDS),
        ("gameobject", "gameobject_template", ("entry", "name", "type", "Data1")),
        ("item", "item_template", ITEM_FIELDS),
    ):
        for row in select(table, fields, ("entry",), requested[kind]):
            entry = int(row["entry"])
            key = (kind, entry)
            if entry not in requested[kind] or key in entities:
                raise ReviewError("Unexpected or duplicate entity template.")
            entities[key] = {"type": kind, "id": entry, "template": row, "spawns": []}

    for kind, table, keys in (
        ("npc", "creature", ("id1", "id2", "id3")),
        ("gameobject", "gameobject", ("id",)),
    ):
        seen = set()
        for row in select(table, SPAWN_FIELDS + keys, keys, requested[kind]):
            guid = int(row["guid"])
            if guid <= 0 or guid in seen:
                raise ReviewError("Invalid or duplicate spawn GUID.")
            seen.add(guid)
            entries = {int(row[k]) for k in keys} & requested[kind]
            if not entries:
                raise ReviewError("Unexpected spawn outside selected dependencies.")
            finite = all(math.isfinite(float(row[f])) for f in
                         ("position_x", "position_y", "position_z", "orientation"))
            for entry in sorted(entries):
                entity = entities.get((kind, entry))
                if entity is not None:
                    # Preserve raw numeric IDs and masks. Invalid coordinates
                    # cannot be interpreted as a verified location.
                    entity["spawns"].append({"raw": row if finite else {
                        k: v for k, v in row.items() if k not in
                        ("position_x", "position_y", "position_z", "orientation")},
                        "coordinateStatus": "unconverted" if finite else "invalid",
                        "availability": "unverified"})

    for qid, record in active.items():
        record["dependencies"] = []
        issues = record["issues"]
        # Replace the original generic dependency warning only for this slice.
        generic = "Entity names, item sources and spawn coordinates not yet collected."
        if generic in issues:
            issues.remove(generic)
        issues.append("Loot candidates are static evidence only; conditions, group/rate, other acquisition methods, map conversion and active spawn availability remain unverified.")
        for kind, entry in sorted(per_quest[qid]):
            entity = entities.get((kind, entry))
            if entity is None:
                record["dependencies"].append({"type": kind, "id": entry, "status": "Unverified"})
                issues.append(f"Missing {kind} template {entry}.")
                continue
            record["dependencies"].append(entity)
            if kind != "item" and not entity["spawns"]:
                issues.append(f"No static spawn observed for {kind} {entry}; may be scripted.")
    return records
