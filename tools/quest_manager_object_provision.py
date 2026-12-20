"""Provision missing ordinary gameobjects using the existing custom loader.

Only direct quest references to absent compiled gameobjects are eligible.
Static, unambiguous outdoor spawn evidence is mandatory; do not infer zone,
phase, active availability, loot ownership or new NPC/item records.
"""
from quest_manager_marker_candidates import candidate
from quest_manager_generate import lua_title
from quest_manager_review import MAX_ID, ReviewError

DIRECT=("startedByGameObjects","finishedByGameObjects","objectObjectives")
MAX_OBJECTS=100
MAX_POINTS=10000

def prepare(records, rows, compiled):
    plans={}
    for record in records:
        qid=record["id"];data=rows[qid]
        direct={i for field in DIRECT for i in data.get(field,[])}
        for entity in record.get("dependencies",[]):
            kind,eid=entity["type"],entity["id"]
            key=(kind,eid)
            if compiled[key]["exists"]:continue
            if kind!="gameobject" or eid not in direct:
                raise ReviewError("Missing compiled NPC/item or indirect source requires dedicated provisioning.")
            template=entity.get("template")
            if (type(eid) is not int or not 1<=eid<=MAX_ID or not isinstance(template,dict)
                or str(template.get("entry"))!=str(eid)):
                raise ReviewError("Missing gameobject template identity.")
            name=template.get("name");lua_title(name)
            points=[];evidence=[]
            for spawn in entity.get("spawns",[]):
                point,reason=candidate(record,entity,spawn)
                if reason:raise ReviewError(f"Gameobject {eid}: {reason}. No source generated.")
                evidence.append(point)
                points.append((point["areaId"],point["codecX"],point["codecY"]))
            if not points or len(points)>MAX_POINTS or len(set(points))!=len(points):
                raise ReviewError("Missing gameobject requires unique, complete static spawn evidence.")
            zones={p[0] for p in points}
            if len(zones)!=1:
                raise ReviewError("Missing gameobject spans multiple map areas; zone assignment requires review.")
            result={"id":eid,"name":name,"zoneID":next(iter(zones)),"points":sorted(points),
                    "evidence":sorted(evidence,key=lambda p:p["guid"])}
            if eid in plans and plans[eid]!=result:
                raise ReviewError("Shared missing gameobject source evidence conflicts.")
            plans[eid]=result
            if len(plans)>MAX_OBJECTS or sum(len(p["points"]) for p in plans.values())>MAX_POINTS:
                raise ReviewError("Missing gameobject provisioning exceeds supported batch.")
    return [plans[i] for i in sorted(plans)]

def generate(plans):
    """Append-only custom source data; use existing loader in isolated compiler."""
    lines=["","-- ISOLATED new gameobject source provisioning.","do",
           "local custom=assert(NQuestieCustomQuestData)",
           "assert(type(custom.sources)=='table' and type(custom.sources.objects)=='table')"]
    for row in plans:
        eid=row["id"];zone=row["zoneID"]
        if type(eid) is not int or not 1<=eid<=MAX_ID or type(zone) is not int or not 1<=zone<=65535:
            raise ReviewError("Invalid new gameobject identity.")
        coords=[]
        for z,a,b in row["points"]:
            if z!=zone or any(type(v) is not int or not 0<=v<=4095 for v in (a,b)) or (a,b)==(0,0):
                raise ReviewError("Invalid new gameobject codec point.")
            coords.append("{%.12f,%.12f}"%((a+0.5)/40.90,(b+0.5)/40.90))
        if not coords:raise ReviewError("No new gameobject coordinates.")
        lines.extend([f"assert(custom.sources.objects[{eid}]==nil,'custom source collision')",
            f"custom.sources.objects[{eid}]={{name={lua_title(row['name'])},zoneID={zone},spawns={{[{zone}]={{{','.join(coords)}}}}}}}"])
    lines.extend(["end",""])
    return chr(10).join(lines)

def expected_points(row):
    return sorted((zone,round(a/40.90,6),round(b/40.90,6)) for zone,a,b in row["points"])
