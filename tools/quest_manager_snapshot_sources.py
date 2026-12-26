"""Offline evidence adapter for the existing bounded dependency collectors.

Only their fixed SELECT shapes are recognised. SQL text from the export is
parsed as data, never executed. No connection, temporary SQL database or
private snapshot extraction. A bounded in-memory projection is built once per review; no private data
is retained on disk. Real-backup performance still requires measurement.
"""
import re
from export_world_quests import HEADER, parse_row, sql_lines
from quest_manager_review import ReviewError
from quest_manager_dependencies import NPC_FIELDS, ITEM_FIELDS, SPAWN_FIELDS
from quest_manager_loot import FIELDS as LOOT_FIELDS, TABLES as LOOT_TABLES
from quest_manager_conditions import FIELDS as CONDITION_FIELDS

FIELDS={
    "creature_template": set(NPC_FIELDS),
    "item_template": set(ITEM_FIELDS),
    "gameobject_template": {"entry","name","type","Data1"},
    "creature": set(SPAWN_FIELDS)|{"id1","id2","id3"},
    "gameobject": set(SPAWN_FIELDS)|{"id"},
    "conditions": set(CONDITION_FIELDS),
    **{table:set(LOOT_FIELDS) for table in LOOT_TABLES},
}
TEXT={"name","ScriptName"}
FLOAT={"Chance","position_x","position_y","position_z","orientation"}
MAX_ROWS=2000
MAX_PARAMS=3000
IDENT=r"[A-Za-z][A-Za-z0-9_]*"
SELECT=re.compile(r"SELECT ((?:`"+IDENT+r"`)(?:,`"+IDENT+r"`)*) FROM ("+IDENT+r") WHERE (.+) LIMIT 2001")
IN=re.compile(r"("+IDENT+r") IN \((%s(?:,%s)*)\)")
EQUAL=re.compile(r"("+IDENT+r")=(%s)")
CONSTANT=re.compile(r"("+IDENT+r") = 0")

def lookup_spec(sql,params):
    """Translate only internal collector predicates, never execute SQL."""
    match=SELECT.fullmatch(sql)
    if not match or len(params)>MAX_PARAMS or any(type(p) is not int for p in params):
        raise ReviewError("Unsupported offline dependency lookup.")
    columns,table,where=match.groups()
    fields=tuple(columns.replace(chr(96),"").split(","))
    allowed=FIELDS.get(table,set())
    if len(fields)!=len(set(fields)) or not set(fields)<=allowed:
        raise ReviewError("Unsupported offline dependency fields.")
    groups=[]
    offset=0
    for raw in where.split(" AND "):
        if raw.startswith("(") and raw.endswith(")"):
            raw=raw[1:-1]
        alternatives=[]
        for clause in raw.split(" OR "):
            m=IN.fullmatch(clause)
            if m:
                key=m[1];count=m[2].count("%s")
                values=frozenset(params[offset:offset+count])
                if offset+count>len(params): raise ReviewError("Invalid lookup parameters.")
                offset+=count
            elif (m:=EQUAL.fullmatch(clause)):
                key=m[1]
                if offset>=len(params): raise ReviewError("Invalid lookup parameters.")
                values=frozenset((params[offset],));offset+=1
            elif (m:=CONSTANT.fullmatch(clause)) and m[1]=="Reference":
                key=m[1];values=frozenset((0,))
            elif clause=="type IN (3,25)":
                key="type";values=frozenset((3,25))
            else:
                raise ReviewError("Unsupported offline dependency predicate.")
            if key not in allowed or key in TEXT or key in FLOAT:
                raise ReviewError("Unsupported offline dependency key.")
            alternatives.append((key,values))
        groups.append(alternatives)
    if offset!=len(params): raise ReviewError("Invalid lookup parameters.")
    return table,fields,groups

MAX_INDEX_ROWS=750000
MAX_TEXT_CHARS=32000000

def reader(path,cancelled=lambda: False):
    """Lazily project supporting tables once, then reuse their compact rows."""
    cache=None
    def check_cancel():
        if cancelled(): raise ReviewError("Import cancelled. Previous review retained.")

    def load():
        tables={}
        active=None;columns=[];projection=();legacy=False
        count=0;text_chars=0
        try:
            for line in sql_lines(path):
                check_cancel()
                if line.startswith("INSERT INTO "):
                    header=HEADER.fullmatch(line.rstrip("\r\n"))
                    active=header[1] if header and header[1] in FIELDS else None
                    if not active: continue
                    columns=[c.strip().strip(chr(96)) for c in header[2].split(",")]
                    if len(columns)!=len(set(columns)):
                        raise ReviewError("Duplicate offline dependency column: "+active)
                    # Older AzerothCore exports have one creature entry
                    # instead of the current three alternative entries.
                    modern={"id1","id2","id3"}
                    legacy=active=="creature" and "id" in columns and not modern.intersection(columns)
                    available=set(columns)&FIELDS[active]
                    if legacy: available.update(modern)
                    projection=tuple(sorted(available))
                    if active not in tables: tables[active]=(projection,[])
                    elif tables[active][0]!=projection:
                        raise ReviewError("Inconsistent offline dependency schema: "+active)
                    continue
                if not active or not line.lstrip().startswith("("): continue
                raw=parse_row(line,columns)
                if legacy: raw.update(id1=raw["id"],id2="0",id3="0")
                values=tuple(raw[k] if k in TEXT else float(raw[k]) if k in FLOAT else int(raw[k]) for k in projection)
                text_chars+=sum(len(v) for k,v in zip(projection,values) if k in TEXT)
                count+=1
                if count>MAX_INDEX_ROWS or text_chars>MAX_TEXT_CHARS:
                    raise ReviewError("Offline source index exceeds safety limit.")
                tables[active][1].append(values)
                if line.rstrip().endswith(";"): active=None
        except ReviewError:
            raise
        except (OSError,ValueError,KeyError,TypeError,OverflowError):
            raise ReviewError("Unable to parse offline dependency evidence.") from None
        return tables

    def query(sql,params):
        nonlocal cache
        table,fields,groups=lookup_spec(sql,params)
        check_cancel()
        if cache is None: cache=load()
        if table not in cache:
            raise ReviewError("Offline dependency table not observed: "+table)
        columns,raw_rows=cache[table]
        positions={k:i for i,k in enumerate(columns)}
        keys={key for group in groups for key,_ in group}
        if not (set(fields)|keys).issubset(positions):
            raise ReviewError("Incomplete offline dependency schema: "+table)
        predicates=[[(positions[k],values) for k,values in group] for group in groups]
        result_positions=[positions[k] for k in fields]
        rows=[]
        for raw in raw_rows:
            check_cancel()
            if all(any(raw[i] in values for i,values in group) for group in predicates):
                rows.append(dict(zip(fields,(raw[i] for i in result_positions))))
                if len(rows)>MAX_ROWS:
                    raise ReviewError("Too many offline dependency rows. Select fewer quests.")
        return rows
    return query
