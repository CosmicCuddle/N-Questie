"""Bounded, read-only catalogue comparison. Never treat absence as deletion.
Comparison covers selected template/addon fields only, not dependencies.
"""
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS, EXCLUDED, MAX_ID, ReviewError
from quest_manager_chains import integer
from quest_manager_master import load
from quest_manager_effective_titles import read_index

PAGE=100
MAX_ROWS=50000

def normalize(row,fields):
    if set(row)!=set(fields): raise ReviewError("Catalogue schema differs from review fields.")
    return {k:None if v is None else str(v) for k,v in row.items()}

def scan(query,master_path,evidence_path):
    master,_=load(master_path)
    names,hidden,digest=read_index(evidence_path,include_absent=True)
    known={entry["id"]:entry for entry in master["records"]}
    protected=set(EXCLUDED)|hidden
    observed=set();results=[];counts={"reviewedUnchanged":0,"compiledUnreviewed":0,"protected":0,"newCandidates":0,"changed":0,"missing":0}
    last=0
    columns=",".join(chr(96)+f+chr(96) for f in QUEST_FIELDS)
    addon_columns=",".join(chr(96)+f+chr(96) for f in ADDON_FIELDS)
    while True:
        page=query(f"SELECT {columns} FROM quest_template WHERE ID > %s ORDER BY ID LIMIT {PAGE}",(last,))
        if len(page)>PAGE: raise ReviewError("Unexpected catalogue page size.")
        if not page: break
        rows={}
        for raw in page:
            row=normalize(raw,QUEST_FIELDS)
            try: q=integer(raw["ID"])
            except ValueError: raise ReviewError("Invalid catalogue ID.") from None
            if not last<q<=MAX_ID or len(observed)>=MAX_ROWS: raise ReviewError("Catalogue limit or ordering violation; no partial scan published.")
            last=q;observed.add(q);rows[q]=row
        selected=sorted(set(rows)&set(known)-protected)
        addons={}
        if selected:
            placeholders=",".join(["%s"]*len(selected))
            for raw in query(f"SELECT {addon_columns} FROM quest_template_addon WHERE ID IN ({placeholders}) LIMIT 2001",tuple(selected)):
                row=normalize(raw,ADDON_FIELDS)
                try: q=integer(raw["ID"])
                except ValueError: raise ReviewError("Invalid catalogue addon ID.") from None
                if q not in selected or q in addons: raise ReviewError("Unexpected catalogue addon row.")
                addons[q]=row
        for q,row in rows.items():
            if q in protected: counts["protected"]+=1;continue
            title=row["LogTitle"] or ""
            if q in known:
                previous=known[q]["sourceReview"];old=previous["source"];old_addon=previous.get("addon");new_addon=addons.get(q)
                if not set(QUEST_FIELDS).issubset(old) or (old_addon is not None and not set(ADDON_FIELDS).issubset(old_addon)):
                    results.append({"id":q,"title":title,"status":"Prior source fields incomplete; re-review required","fields":[],"selectable":True});counts["changed"]+=1;continue
                changed=[f"quest_template.{k}" for k in QUEST_FIELDS if row[k]!=(None if old.get(k) is None else str(old[k]))]
                if (old_addon is None)!=(new_addon is None): changed.append("quest_template_addon.row presence")
                elif old_addon is not None:
                    changed.extend(f"quest_template_addon.{k}" for k in ADDON_FIELDS if new_addon[k]!=(None if old_addon.get(k) is None else str(old_addon[k])))
                if changed:
                    results.append({"id":q,"title":title,"status":"Source fields changed","fields":changed,"selectable":True});counts["changed"]+=1
                else: counts["reviewedUnchanged"]+=1
            elif q in names: counts["compiledUnreviewed"]+=1
            else:
                results.append({"id":q,"title":title,"status":"Absent from selected master and compiled index","fields":[],"selectable":True});counts["newCandidates"]+=1
    for q in sorted(set(known)-observed-protected):
        results.append({"id":q,"title":known[q]["sourceReview"]["source"]["LogTitle"],"status":"Not observed; deletion unverified","fields":[],"selectable":False});counts["missing"]+=1
    return {"scope":"template and addon fields only; private master and selected compiled index",
            "masterRevision":master["revision"],"masterSha256":master["sha256"],"evidenceSha256":digest,
            "observed":len(observed),"counts":counts,"records":sorted(results,key=lambda r:r["id"]),
            "generationApproved":False,"limitations":"No dependency, condition, localisation, loot, map, or eligibility comparison. Absence is not deletion or newness proof."}
