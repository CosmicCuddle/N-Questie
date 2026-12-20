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
    selected=set(seeds);frontier=selected-EXCLUDED;visited=set();edges=set()
    if not selected or len(selected)>MAX_BATCH or any(type(q) is not int or not 1<=q<=MAX_ID for q in selected):
        raise ReviewError("Invalid chain seed selection.")
    rounds=0
    while frontier:
        rounds+=1
        if rounds>MAX_ROUNDS: raise ReviewError("Chain depth limit reached; use a narrower selection.")
        ids=sorted(frontier);visited.update(frontier);found=set()
        for table,fields in FIELDS.items():
            params=[];clauses=[]
            for key in ("ID",*fields):
                values=ids+[-q for q in ids] if key=="PrevQuestID" else ids
                clauses.append(key+" IN ("+",".join(["%s"]*len(values))+")");params.extend(values)
            columns=",".join(chr(96)+f+chr(96) for f in ("ID",*fields))
            rows=query(f"SELECT {columns} FROM {table} WHERE ("+" OR ".join(clauses)+") LIMIT 2001",tuple(params))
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

def attach(records,seeds,edges):
    for row in records:
        if row["status"]!="Review required": continue
        qid=row["id"]
        row["chainEvidence"]={"seed":qid in seeds,"scope":"observed direct raw link fields only",
            "links":[{"sourceQuest":q,"field":field,"rawValue":v,"targetQuest":abs(v),
                      "protectedEndpoint":q in EXCLUDED or abs(v) in EXCLUDED} for q,field,v in edges if qid in (q,abs(v))],
            "eligibility":"unverified","limitations":"Exclusive groups, scripts and conditions not traversed; missing records are unknown."}
    return records
