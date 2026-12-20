"""Isolated marker compiler helpers. Only append to an existing entity.
The compiled old-point guard uses codec equality; raw old coordinates are
copied unchanged. No owner approval, runtime registration or install output.
"""
import math
from quest_manager_marker_candidates import proposals
from quest_manager_review import ReviewError, MAX_ID
from quest_manager_mapdata import OUTDOOR

def codec(point):
    zone,x,y=point
    if type(zone) is not int or not 0<=zone<=65535: raise ReviewError("Invalid old marker area.")
    if (x,y)==(-1,-1): return zone,0,0
    if not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=101 for v in (x,y)):
        raise ReviewError("Unsupported old marker coordinates.")
    a,b=round(x*40.90),round(y*40.90)
    if not (0<=a<=4095 and 0<=b<=4095) or (a,b)==(0,0) or max(abs(x-a/40.90),abs(y-b/40.90))>0.000001:
        raise ReviewError("Old point differs from decoded codec grid.")
    return zone,a,b

def prepare(record,entity,client):
    result=proposals(record,entity,client)
    if not client["exists"] or not result["proposedAppend"] or result["unresolved"]:
        raise ReviewError("Complete unambiguous static marker proposal required.")
    kind,eid=entity["type"],entity["id"]
    if kind not in ("npc","gameobject") or type(eid) is not int or not 1<=eid<=MAX_ID:
        raise ReviewError("Unsupported marker entity.")
    old=sorted(codec(p) for p in result["expectedOldPoints"])
    additions=sorted((p["areaId"],p["codecX"],p["codecY"]) for p in result["proposedAppend"])
    if len(set(additions))!=len(additions) or set(old)&set(additions): raise ReviewError("Duplicate marker addition.")
    if len(old)+len(additions)>50000 or len({p[0] for p in old+additions})>255:
        raise ReviewError("Marker codec capacity exceeded.")
    return {"kind":kind,"id":eid,"old":old,"append":additions,"proposal":result}


def select_reviewed(records, compiled, selection):
    """Recompute explicitly selected static proposals from fresh compiled evidence.

    Shared entities must agree across selected master records. Confirmation
    permits isolated staging only, not native eligibility or installation.
    """
    if not isinstance(selection, list) or not 1 <= len(selection) <= 100:
        raise ReviewError("Choose 1-100 reviewed marker entities.")
    selected = {}
    for entry in selection:
        if not isinstance(entry, dict) or set(entry) != {"kind", "id", "proposal"}:
            raise ReviewError("Invalid reviewed marker selection.")
        kind, eid = entry["kind"], entry["id"]
        if kind not in ("npc", "gameobject") or type(eid) is not int or not 1 <= eid <= MAX_ID:
            raise ReviewError("Invalid reviewed marker entity.")
        key = (kind, eid)
        if key in selected or key not in compiled:
            raise ReviewError("Duplicate or missing compiled marker entity.")
        selected[key] = entry["proposal"]
    plans = {}
    for record in records:
        for entity in record.get("dependencies", []):
            key = (entity.get("type"), entity.get("id"))
            if key not in selected:
                continue
            if record.get("status") != "Review required":
                raise ReviewError("Marker source is not a reviewable record.")
            plan = prepare(record, entity, compiled[key])
            if plan["proposal"] != selected[key] or (key in plans and plans[key] != plan):
                raise ReviewError("Marker evidence changed or shared source conflicts; review again.")
            plans[key] = plan
    if set(plans) != set(selected):
        raise ReviewError("Selected marker source is absent from reviewed records.")
    return [plans[key] for key in sorted(plans)]


def lua_rows(rows):
    return "{"+",".join("{%d,%d,%d}"%tuple(p) for p in rows)+"}"

def generate(plans,kind):
    """Return an inert Lua callback; caller must explicitly stage in a copy."""
    if kind not in ("npc","gameobject") or not plans or len(plans)>100: raise ReviewError("Invalid marker staging batch.")
    entries=[];seen=set()
    for p in plans:
        eid=p["id"]
        if p["kind"]!=kind or type(eid) is not int or not 1<=eid<=MAX_ID or eid in seen: raise ReviewError("Invalid marker staging entity.")
        seen.add(eid)
        for key in ("old","append"):
            for row in p[key]:
                if len(row)!=3 or any(type(v) is not int for v in row) or not (0<=row[0]<=65535 and 0<=row[1]<=4095 and 0<=row[2]<=4095):
                    raise ReviewError("Invalid marker codec tuple.")
        if len(p["old"])+len(p["append"])>50000 or len({row[0] for row in p["old"]+p["append"]})>255: raise ReviewError("Marker codec capacity exceeded.")
        if not p["append"] or any(z not in OUTDOOR or (a,b)==(0,0) for z,a,b in p["append"]): raise ReviewError("Unsupported marker addition.")
        if len(set(p["append"]))!=len(p["append"]) or set(p["old"])&set(p["append"]): raise ReviewError("Duplicate marker addition.")
        entries.append(f"    [{eid}]={{old={lua_rows(p['old'])},append={lua_rows(p['append'])}}},")
    key=7 if kind=="npc" else 4
    return chr(10).join(["local plans={",*entries,"}","return function(database,keys)",
        f"    if type(database)~='table' or type(keys)~='table' or keys.spawns~={key} then return nil, 'schema' end",
        "    local updates={}",
        "    local function signature(z,x,y) return z..'/'..x..'/'..y end",
        "    for id,plan in pairs(plans) do",
        "        local row=database[id]; if type(row)~='table' then return nil, 'missing entity' end",
        "        local old=row[keys.spawns]; if old~=nil and type(old)~='table' then return nil, 'invalid spawns' end",
        "        local counts,copy={},{}; local zones=0",
        "        for _,p in ipairs(plan.old) do local k=signature(p[1],p[2],p[3]);counts[k]=(counts[k] or 0)+1 end",
        "        for z,points in pairs(old or {}) do",
        "            if type(z)~='number' or z%1~=0 or z<0 or z>65535 or type(points)~='table' then return nil, 'invalid zone' end",
        "            zones=zones+1;copy[z]={};local count=0",
        "            for j,p in pairs(points) do",
        "                if type(j)~='number' or j%1~=0 or j<1 or j>#points or type(p)~='table' or #p~=2 or type(p[1])~='number' or type(p[2])~='number' then return nil, 'invalid point' end",
        "                local x,y=p[1],p[2]; local a,b",
        "                if x==-1 and y==-1 then a,b=0,0 else",
        "                    if not (x>=0 and y>=0 and x<=101 and y<=101) then return nil, 'invalid coordinate' end",
        "                    a,b=math.floor(x*40.90),math.floor(y*40.90)",
        "                    if a>4095 or b>4095 then return nil, 'codec range' end",
        "                end",
        "                local k=signature(z,a,b);if not counts[k] or counts[k]==0 then return nil, 'old marker mismatch' end",
        "                counts[k]=counts[k]-1;copy[z][j]={x,y};count=count+1",
        "            end",
        "            if count~=#points then return nil, 'sparse points' end",
        "        end",
        "        for _,count in pairs(counts) do if count~=0 then return nil, 'old marker mismatch' end end",
        "        for _,p in ipairs(plan.append) do",
        "            local z,a,b=p[1],p[2],p[3];if not copy[z] then copy[z]={};zones=zones+1 end",
        "            if zones>255 or #copy[z]>=65535 then return nil, 'codec capacity' end",
        "            copy[z][#copy[z]+1]={(a+0.5)/40.90,(b+0.5)/40.90}",
        "        end",
        "        updates[id]={[keys.spawns]=copy}",
        "    end","    return updates","end",""])

def expected_points(plan):
    return sorted((z,-1,-1) if (a,b)==(0,0) else (z,round(a/40.90,6),round(b/40.90,6)) for z,a,b in plan["old"]+plan["append"])
