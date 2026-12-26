"""Offline evidence adapter for the existing bounded dependency collectors.

Only their fixed SELECT shapes are recognised. SQL text from the export is
parsed as data, never executed. No connection, temporary SQL database or
private snapshot extraction. Each lookup streams the export; performance on
large real backups must be measured before enabling this in the GUI.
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

def reader(path,cancelled=lambda: False):
    def query(sql,params):
        table,fields,groups=lookup_spec(sql,params)
        keys={key for group in groups for key,_ in group}
        required=set(fields)|keys
        active=False;seen=False;columns=[];rows=[]
        try:
            for line in sql_lines(path):
                if cancelled(): raise ReviewError("Import cancelled. Previous review retained.")
                if line.startswith("INSERT INTO "):
                    header=HEADER.fullmatch(line.rstrip("\r\n"))
                    active=bool(header and header[1]==table)
                    if active:
                        columns=[c.strip().strip(chr(96)) for c in header[2].split(",")]
                        if len(columns)!=len(set(columns)) or not required.issubset(columns):
                            raise ReviewError("Incomplete offline dependency schema: "+table)
                        seen=True
                    continue
                if not active or not line.lstrip().startswith("("): continue
                raw=parse_row(line,columns)
                if all(any(int(raw[key]) in values for key,values in group) for group in groups):
                    result={k:(raw[k] if k in TEXT else float(raw[k]) if k in FLOAT else int(raw[k])) for k in fields}
                    rows.append(result)
                    if len(rows)>MAX_ROWS:
                        raise ReviewError("Too many offline dependency rows. Select fewer quests.")
                if line.rstrip().endswith(";"): active=False
        except ReviewError:
            raise
        except (OSError,ValueError,KeyError,TypeError,OverflowError):
            raise ReviewError("Unable to parse offline dependency evidence: "+table) from None
        if not seen:
            raise ReviewError("Offline dependency table not observed: "+table)
        return rows
    return query
