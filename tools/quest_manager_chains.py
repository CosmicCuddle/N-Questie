"""Bounded raw quest-link discovery within the caller's read-only snapshot.
Edges are evidence, not interpreted prerequisites, eligibility or ordering.
No group expansion, condition evaluation, or protected-record traversal.
"""
from quest_manager_review import MAX_ID, MAX_BATCH, EXCLUDED, ReviewError

FIELDS={"quest_template":("RewardNextQuest",),
        "quest_template_addon":("PrevQuestID","NextQuestID","BreadcrumbForQuestId")}
MAX_ROUNDS=20

def integer(value):
    if type(value) is int: return value
    if isinstance(value,str) and value.lstrip("-").isdigit() and len(value)<=10: return int(value)
    raise ValueError("noninteger chain field")

def discover(seeds,query):
    """Use the existing parameterised database query boundary."""
    def fetch_rows(table,fields,ids):
        params=[];clauses=[]
        for key in ("ID",*fields):
            values=ids+[-q for q in ids] if key=="PrevQuestID" else ids
            clauses.append(key+" IN ("+",".join(["%s"]*len(values))+")");params.extend(values)
        columns=",".join(chr(96)+f+chr(96) for f in ("ID",*fields))
        return query(f"SELECT {columns} FROM {table} WHERE ("+" OR ".join(clauses)+") LIMIT 2001",tuple(params))
    return discover_rows(seeds,fetch_rows)

def discover_rows(seeds,fetch_rows):
    selected=set(seeds);frontier=selected-EXCLUDED;visited=set();edges=set()
    if not selected or len(selected)>MAX_BATCH or any(type(q) is not int or not 1<=q<=MAX_ID for q in selected):
        raise ReviewError("Invalid chain seed selection.")
    rounds=0
    while frontier:
        rounds+=1
        if rounds>MAX_ROUNDS: raise ReviewError("Chain depth limit reached; use a narrower selection.")
        ids=sorted(frontier);visited.update(frontier);found=set()
        for table,fields in FIELDS.items():
            rows=fetch_rows(table,fields,ids)
            if len(rows)>2000: raise ReviewError("Too many chain records; use a narrower selection.")
            seen=set()
            for row in rows:
                try:
                    if set(row)!={"ID",*fields}: raise ValueError()
                    q=integer(row["ID"]);values={f:integer(row[f]) for f in fields}
                    if not 1<=q<=MAX_ID or q in seen or any(abs(v)>MAX_ID or (f!="PrevQuestID" and v<0) for f,v in values.items()): raise ValueError()
                except (TypeError,ValueError,KeyError,OverflowError): raise ReviewError("Invalid chain source fields.") from None
                seen.add(q)
                if q not in frontier and not any(abs(v) in frontier for v in values.values()): raise ReviewError("Unexpected chain query record.")
                for field,value in values.items():
                    if not value: continue
                    target=abs(value)
                    # Do not expand through excluded rows or their unrelated links.
                    if q in EXCLUDED or target in EXCLUDED:
                        if q in frontier or target in frontier:
                            edges.add((q,field,value));found.update((q,target))
                        continue
                    if q in frontier or target in frontier:
                        edges.add((q,field,value));found.update((q,target))
        selected.update(found)
        if len(selected)>MAX_BATCH: raise ReviewError("Linked chain exceeds 100 quest IDs; use selected-ID review instead.")
        frontier=selected-visited-EXCLUDED
    return sorted(selected),sorted(edges)

MAX_SNAPSHOT_ROWS=100000

def discover_snapshot(seeds,path,cancelled=lambda: False):
    """Discover raw links from a local HeidiSQL export, never executing SQL.

    Index only the chain fields in one streaming pass. Missing INSERT
    sections or columns are not proof of absence; refuse incomplete evidence.
    This is a static export, not an assertion of current realm eligibility.
    """
    from export_world_quests import HEADER, parse_row, sql_lines
    if not seeds or len(seeds)>MAX_BATCH or any(type(q) is not int or not 1<=q<=MAX_ID for q in seeds):
        raise ReviewError("Invalid chain seed selection.")
    if not set(seeds)-EXCLUDED:
        return sorted(set(seeds)),[]
    index={table:{} for table in FIELDS}
    seen=set()
    active=None
    cols=[]
    def check_cancel():
        if cancelled(): raise ReviewError("Import cancelled. Previous review retained.")
    try:
        for line in sql_lines(path):
            check_cancel()
            if line.startswith("INSERT INTO "):
                header=HEADER.fullmatch(line.rstrip("\r\n"))
                active=header[1] if header and header[1] in FIELDS else None
                if active:
                    cols=[s.strip().strip(chr(96)) for s in header[2].split(",")]
                    if len(cols)!=len(set(cols)):
                        raise ReviewError("Duplicate column in snapshot chain table.")
                    if not {"ID",*FIELDS[active]}.issubset(cols):
                        raise ReviewError("Snapshot chain fields unavailable: "+active)
                    seen.add(active)
                continue
            if not active or not line.lstrip().startswith("("): continue
            row=parse_row(line,cols)
            q=integer(row["ID"])
            values={f:integer(row[f]) for f in FIELDS[active]}
            if not 1<=q<=MAX_ID or q in index[active] or any(abs(v)>MAX_ID or (f!="PrevQuestID" and v<0) for f,v in values.items()):
                raise ReviewError("Invalid or duplicate snapshot chain record.")
            if len(index[active])>=MAX_SNAPSHOT_ROWS:
                raise ReviewError("Snapshot chain index exceeds safety limit.")
            index[active][q]={"ID":q,**values}
            if line.rstrip().endswith(";"): active=None
    except ReviewError:
        raise
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        raise ReviewError("Unable to parse snapshot chain evidence.") from None
    if seen!=set(FIELDS):
        raise ReviewError("Snapshot chain tables not observed; linked discovery unverified.")
    def fetch_rows(table,fields,ids):
        wanted=set(ids);rows=[]
        for q,row in index[table].items():
            check_cancel()
            if q in wanted or any(abs(row[f]) in wanted for f in fields):
                rows.append(row)
                if len(rows)>2000: break
        return rows
    return discover_rows(seeds,fetch_rows)


def attach(records,seeds,edges):
    for row in records:
        if row["status"]!="Review required": continue
        qid=row["id"]
        row["chainEvidence"]={"seed":qid in seeds,"scope":"observed direct raw link fields only",
            "links":[{"sourceQuest":q,"field":field,"rawValue":v,"targetQuest":abs(v),
                      "protectedEndpoint":q in EXCLUDED or abs(v) in EXCLUDED} for q,field,v in edges if qid in (q,abs(v))],
            "eligibility":"unverified","limitations":"Exclusive groups, scripts and conditions not traversed; missing records are unknown."}
    return records

def review_snapshot(seeds,path,cancelled=lambda: False,*,discover_chain=True,collect_sources=False,map_dbc=None):
    """Review discovered IDs against the same local export.

    Reject a changed file rather than combining evidence from two revisions.
    Metadata checks detect ordinary replacement/editing, not malicious races.
    """
    from pathlib import Path
    from quest_manager_review import read_snapshot, preview
    source=Path(path)
    def identity():
        st=source.stat()
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    try:
        before=identity()
        ids,edges=discover_snapshot(seeds,source,cancelled) if discover_chain else (sorted(set(seeds)),[])
        records=preview(ids,*read_snapshot(source,ids,cancelled))
        if collect_sources:
            from quest_manager_snapshot_sources import reader
            from quest_manager_dependencies import collect
            from quest_manager_conditions import collect_conditions
            query=reader(source,cancelled)
            collect(records,query)
            collect_conditions(records,query)
            for record in records:
                if record["status"]=="Review required":
                    record["issues"].append("Supporting sources read from a historical offline export; current realm state and eligibility remain unverified.")
        if map_dbc and collect_sources:
            from quest_manager_coordinates import attach as attach_map_evidence
            attach_map_evidence(records,map_dbc,cancelled)
        if identity()!=before:
            raise ReviewError("World export changed during review. Choose a stable backup.")
        if cancelled(): raise ReviewError("Import cancelled. Previous review retained.")
        return attach(records,seeds,edges) if discover_chain else records
    except ReviewError:
        raise
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        raise ReviewError("Unable to review snapshot. Check the local export format.") from None
