"""Read-only source and marker reconciliation against the real compiled client.
Existing marker evidence is not active spawn, terrain, drop or native proof.
No entity patches are generated here.
"""
import math
import re
from pathlib import Path
from quest_manager_review import ReviewError, MAX_ID
from quest_manager_mapdata import OUTDOOR
from quest_manager_marker_candidates import proposals

# The actual spawnlist codec uses 12-bit pairs / 40.90. Allow one
# quantisation step plus six-decimal diagnostic rounding, not a gameplay radius.
TOLERANCE=1/40.90+0.000002
MAX_POINTS=50000

def plan(records):
    wanted=set()
    for row in records:
        for e in row.get("dependencies",[]):
            kind,eid=e.get("type"),e.get("id")
            if kind not in ("npc","gameobject","item") or type(eid) is not int or not 1<=eid<=MAX_ID:
                raise ReviewError("Invalid source identity.")
            wanted.add((kind,eid))
    if not wanted or len(wanted)>1000: raise ReviewError("Source dependency limit exceeded.")
    return wanted

def diagnostic(wanted):
    lines=[]
    for kind,eid in sorted(wanted):
        fn={"npc":"QueryNPCSingle","gameobject":"QueryObjectSingle","item":"QueryItemSingle"}[kind]
        lines.append(f"        do local query=QuestieDB.{fn}; local id={eid}; local exists=query(id,'name')~=nil; print('NQ_MANAGER_SOURCE {kind} {eid} '..(exists and '1' or '0')); if exists then")
        if kind=="item":
            lines.append("            for _,field in ipairs({'npcDrops','objectDrops','itemDrops','vendors'}) do local ids=query(id,field) or {}; for _,source in ipairs(ids) do print('NQ_MANAGER_DROP '..id..' '..field..' '..source) end end")
        else:
            lines.append(f"            for zone,points in pairs(query(id,'spawns') or {{}}) do for _,point in ipairs(points) do print(string.format('NQ_MANAGER_POINT {kind} {eid} %d %.6f %.6f',zone,point[1],point[2])) end end")
        lines.append("        end end")
    return chr(10).join(lines)

def read(path,wanted):
    result={};count=0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m=re.fullmatch(r"NQ_MANAGER_SOURCE (npc|gameobject|item) ([0-9]+) ([01])",line)
        if m:
            key=(m[1],int(m[2]))
            if key not in wanted or key in result: raise ReviewError("Unexpected compiled source.")
            result[key]={"exists":m[3]=="1","points":[],"drops":[]}
            continue
        m=re.fullmatch(r"NQ_MANAGER_POINT (npc|gameobject) ([0-9]+) ([0-9]+) (-?[0-9]+\.[0-9]+) (-?[0-9]+\.[0-9]+)",line)
        if m:
            key=(m[1],int(m[2]));zone,x,y=int(m[3]),float(m[4]),float(m[5])
            if key not in result or not result[key]["exists"] or not 0<=zone<=65535 or not all(math.isfinite(v) and -1<=v<=101 for v in (x,y)):
                raise ReviewError("Invalid compiled point.")
            result[key]["points"].append((zone,x,y));count+=1
        else:
            m=re.fullmatch(r"NQ_MANAGER_DROP ([0-9]+) (npcDrops|objectDrops|itemDrops|vendors) ([0-9]+)",line)
            if m:
                key=("item",int(m[1]));eid=int(m[3])
                if key not in result or not result[key]["exists"] or not 1<=eid<=MAX_ID: raise ReviewError("Invalid compiled item source.")
                result[key]["drops"].append((m[2],eid));count+=1
            elif line.startswith(("NQ_MANAGER_SOURCE ","NQ_MANAGER_POINT ","NQ_MANAGER_DROP ")):
                raise ReviewError("Malformed compiled source diagnostic.")
        if count>MAX_POINTS: raise ReviewError("Compiled source evidence exceeds limit.")
    if set(result)!=wanted: raise ReviewError("Incomplete compiled source evidence.")
    for entity in result.values():
        entity["points"].sort();entity["drops"].sort()
    return result

def compare_spawn(spawn,points):
    matches=[]
    for candidate in spawn.get("mapCandidates",[]):
        if candidate.get("questieMapStatus")!="candidate only": continue
        zone=candidate.get("areaId");mapping=OUTDOOR.get(zone)
        if not mapping or candidate.get("uiMapID")!=mapping[0]: continue
        _,physical,width,height,left,top=mapping
        raw=spawn.get("raw",{})
        try:
            if int(raw["map"])!=physical: continue
            expected_x=(left-float(raw["position_y"]))/width*100
            expected_y=(top-float(raw["position_x"]))/height*100
        except (KeyError,TypeError,ValueError,OverflowError): continue
        x,y=candidate.get("questiePercentX"),candidate.get("questiePercentY")
        if type(x) not in (int,float) or type(y) not in (int,float) or not (0<=x<=100 and 0<=y<=100): continue
        if not (math.isfinite(expected_x) and math.isfinite(expected_y)) or max(abs(x-expected_x),abs(y-expected_y))>0.000001: continue
        for index,(z,a,b) in enumerate(points):
            if z==zone and 0<=a<=100 and 0<=b<=100 and max(abs(a-x),abs(b-y))<=TOLERANCE:
                matches.append(index)
    return sorted(set(matches))

def reconcile(records,compiled):
    review=[]
    for row in records:
        entities=[]
        for entity in row.get("dependencies",[]):
            kind,eid=entity["type"],entity["id"];client=compiled[kind,eid]
            result={"type":kind,"id":eid,"clientExists":client["exists"]}
            if kind=="item":
                candidates=[c for r in row.get("lootEvidence",[]) if r["item"]==eid for c in r["candidates"]]
                owners={(c["owner"]["type"],c["owner"]["id"]) for c in candidates if c.get("owner")}
                links={(("npc" if f=="npcDrops" else "gameobject"),i) for f,i in client["drops"] if f in ("npcDrops","objectDrops")}
                result.update(serverStaticOwners=sorted(owners),clientDirectLootOwners=sorted(links),
                              serverOnly=sorted(owners-links),clientOnly=sorted(links-owners),
                              unresolvedServerPaths=sum(not c.get("owner") for c in candidates),
                              otherClientSources=[list(v) for v in client["drops"] if v[0] not in ("npcDrops","objectDrops")],
                              status="direct-source sets agree" if client["exists"] and owners and owners==links and all(c.get("owner") for c in candidates) else "source review required")
            else:
                points=client["points"];matched=set();spawns=[]
                for spawn in entity.get("spawns",[]):
                    indices=compare_spawn(spawn,points);matched.update(indices)
                    spawns.append({"guid":spawn.get("raw",{}).get("guid"),"matchedClientPointIndices":indices,
                                   "status":"coordinate candidate matches" if len(indices)==1 else "ambiguous" if indices else "unmatched or unconverted"})
                result.update(markerProposals=proposals(row,entity,client),compiledPoints=[list(v) for v in points],serverSpawns=spawns,
                              unmatchedClientPoints=[index for index in range(len(points)) if index not in matched],
                              status="coordinate candidates agree" if client["exists"] and spawns and points and all(len(v["matchedClientPointIndices"])==1 for v in spawns) and len(matched)==len(points)==len(spawns) else "marker review required")
            entities.append(result)
        review.append({"id":row["id"],"entities":entities})
    return {"records":review,"coordinateTolerancePercent":TOLERANCE,"status":"static review only",
            "markerApproval":False,"nativeValidation":"pending","limitations":["Inactive append-only marker proposals only; no runtime entity corrections generated.","Static coordinates and loot links do not establish active spawn, terrain zone, conditions or eligibility."]}

def review_lines(report, qid):
    """Plain-language summary of the recorded static review, not approval."""
    record=next((r for r in report.get("records",[]) if r["id"]==qid),None)
    if record is None:
        return []
    lines=["","Source and map checks (static evidence only):"]
    def owners(values):
        return ", ".join(f"{kind} {eid}" for kind,eid in values)
    for e in record["entities"]:
        lines.append(f"  {e['type']} {e['id']}: {e['status']}")
        if not e["clientExists"]:
            lines.append("    Missing from compiled Questie data.")
        if e["type"]=="item":
            if e["serverOnly"]:lines.append("    World-only loot links: "+owners(e["serverOnly"]))
            if e["clientOnly"]:lines.append("    Questie-only loot links: "+owners(e["clientOnly"]))
            if e["unresolvedServerPaths"]:lines.append(f"    Unresolved loot paths: {e['unresolvedServerPaths']}")
            if e["otherClientSources"]:lines.append("    Other Questie sources (preserved): "+owners(e["otherClientSources"]))
            if e["serverOnly"] or e["clientOnly"] or e["unresolvedServerPaths"]:
                lines.append("    Existing item loot links are not automatically corrected.")
        else:
            spawns=e["serverSpawns"]
            matched=sum(v["status"]=="coordinate candidate matches" for v in spawns)
            lines.append(f"    {matched}/{len(spawns)} world spawns match a single compiled point; {len(e['unmatchedClientPoints'])} unmatched Questie points.")
            proposal=e.get("markerProposals") or {}
            if proposal.get("proposedAppend"):
                lines.append(f"    {len(proposal['proposedAppend'])} optional static marker additions.")
            if proposal.get("unresolved"):
                lines.append("    Some map evidence is unresolved; no automatic replacement.")
    lines.append("  Native spawn availability, loot eligibility and gameplay remain unverified.")
    return lines
