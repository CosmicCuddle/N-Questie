"""Reverse discovery of possible item sources; never simulate loot or eligibility."""
from collections import defaultdict
from quest_manager_review import MAX_ID, ReviewError

TABLES = frozenset(("creature_loot_template", "gameobject_loot_template",
                    "reference_loot_template"))
FIELDS = ("Entry", "Item", "Reference", "Chance", "QuestRequired",
          "LootMode", "GroupId", "MinCount", "MaxCount")
MAX_DEPTH = 8
MAX_PATHS = 256
MAX_ITEMS = 100
MAX_ROWS = 2000


def discover(items, query):
    """Return item-keyed review candidates, with complete observed row paths.

    Reverse edges follow abs(Reference) as the pinned core does. A path
    does not prove the group, chance, conditions or script permits a drop.
    Cycles/depth/path/row limits refuse the batch rather than truncate silently.
    """
    items = sorted(set(items))
    if len(items) > MAX_ITEMS or any(type(i) is not int or not 1 <= i <= MAX_ID for i in items):
        raise ReviewError("Select fewer distinct loot items.")
    result = {i: [] for i in items}
    if not items:
        return result

    def select(table, fields, condition, params):
        columns = ",".join(chr(96)+f+chr(96) for f in fields)
        rows = query(f"SELECT {columns} FROM {table} WHERE {condition} LIMIT {MAX_ROWS+1}", tuple(params))
        if len(rows) > MAX_ROWS or any(set(r) != set(fields) for r in rows):
            raise ReviewError("Loot dependency limit or schema mismatch.")
        return rows

    def rows_for(table, key, ids, plain=False):
        if not ids:
            return []
        ids = sorted(set(ids))
        params = ids if plain else ids + [-i for i in ids]
        clause = f"{key} IN (" + ",".join(["%s"]*len(params)) + ")"
        if plain:
            clause += " AND Reference = 0"
        rows = select(table, FIELDS, clause, params)
        for row in rows:
            ref = int(row["Reference"])
            if not 1 <= int(row["Entry"]) <= MAX_ID:
                raise ReviewError("Invalid loot entry.")
            if plain and (ref != 0 or int(row["Item"]) not in ids):
                raise ReviewError("Unexpected direct loot row.")
            if not plain and abs(ref) not in ids:
                raise ReviewError("Unexpected reference loot row.")
        return rows

    roots = []
    # A root is a creature/object loot template, not the creature/object entry.
    root_tables = ("creature_loot_template", "gameobject_loot_template")
    frontier = []
    for table in (*root_tables, "reference_loot_template"):
        for row in rows_for(table, "Item", items, plain=True):
            item = int(row["Item"])
            path = [{"table": table, "row": row}]
            entry = int(row["Entry"])
            if table == "reference_loot_template":
                frontier.append((item, entry, (entry,), path))
            else:
                roots.append((item, table, entry, path))
    depth = 0
    while frontier:
        if depth >= MAX_DEPTH or len(frontier)+len(roots)>MAX_PATHS:
            raise ReviewError("Loot reference depth/path limit reached; review smaller batch.")
        depth += 1
        by_ref = defaultdict(list)
        for state in frontier:
            by_ref[state[1]].append(state)
        following = []
        for table in (*root_tables, "reference_loot_template"):
            for row in rows_for(table, "Reference", by_ref):
                ref, entry = abs(int(row["Reference"])), int(row["Entry"])
                for item, _, visited, path in by_ref[ref]:
                    extended = [{"table": table, "row": row}] + path
                    if table == "reference_loot_template":
                        if entry in visited:
                            raise ReviewError("Cyclic loot reference; review source tables.")
                        following.append((item, entry, visited+(entry,), extended))
                    else:
                        roots.append((item, table, entry, extended))
                    if len(following)+len(roots)>MAX_PATHS:
                        raise ReviewError("Loot reference path limit reached; select fewer items.")
        frontier = following
    if len(roots)>MAX_PATHS:
        raise ReviewError("Too many loot source paths.")

    # Resolve ownership using core GetLootId semantics, not Entry==NPC.
    owners = defaultdict(list)
    for table, kind, owner, key, fields in (
        (root_tables[0], "npc", "creature_template", "lootid", ("entry", "name", "lootid")),
        (root_tables[1], "gameobject", "gameobject_template", "Data1",
         ("entry", "name", "type", "Data1")),
    ):
        ids = sorted({entry for _, t, entry, _ in roots if t == table})
        if not ids:
            continue
        condition = f"{key} IN (" + ",".join(["%s"]*len(ids)) + ")"
        if kind == "gameobject":
            condition += " AND type IN (3,25)"
        for row in select(owner, fields, condition, ids):
            entry, lootid = int(row["entry"]), int(row[key])
            if not 1 <= entry <= MAX_ID or lootid not in ids or (kind=="gameobject" and int(row["type"]) not in (3,25)):
                raise ReviewError("Unexpected loot owner.")
            owners[table, lootid].append({"type": kind, "id": entry})
    count = 0
    for item, table, entry, path in roots:
        for owner in owners[table, entry] or [None]:
            count += 1
            if count > MAX_PATHS:
                raise ReviewError("Too many candidate loot owners; select fewer items.")
            result[item].append({"owner": owner, "lootTemplate": entry, "path": path,
                                 "availability": "unverified", "scope": "possible-static-loot"})
    return result
