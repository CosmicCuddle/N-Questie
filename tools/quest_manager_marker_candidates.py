"""Generate inactive, append-only outdoor marker proposals from static evidence.
Cached world zone/area fields can be stale. Native terrain and availability
remain mandatory; neither a proposal nor a coordinate match is approval.
"""
import hashlib
import math
import re
from quest_manager_mapdata import OUTDOOR, SOURCE_BLOBS
from quest_manager_draft_file import _encode
from quest_manager_review import MAX_ID

def evidence_hash(value):
    return hashlib.sha256(_encode(value)).hexdigest()

def number(raw,key,maximum):
    value=raw.get(key)
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,10}",value): value=int(value)
    if type(value) is not int or not 0<=value<=maximum: raise ValueError(key)
    return value

def candidate(record,entity,spawn):
    raw=spawn.get("raw",{});kind=entity["type"];eid=entity["id"]
    try:
        if kind not in ("npc","gameobject") or spawn.get("coordinateStatus") not in ("candidate","ambiguous"): return None,"unconverted or unsupported spawn"
        evidence=record.get("mapEvidence",{})
        if evidence.get("source")!="Local WorldMapArea.dbc" or not re.fullmatch(r"[0-9a-f]{64}",str(evidence.get("sha256",""))) or tuple(evidence.get("questieMapSourceBlobs",()))!=SOURCE_BLOBS:
            return None,"missing local map evidence"
        guid=number(raw,"guid",4294967295);zone=number(raw,"zoneId",65535);area=number(raw,"areaId",65535)
        if not guid or not zone or not area: return None,"stored zone or area unknown"
        if number(raw,"spawnMask",255)!=1 or number(raw,"phaseMask",4294967295)!=1:
            return None,"phased or nonordinary spawn"
        if kind=="npc":
            if [number(raw,k,MAX_ID) for k in ("id1","id2","id3")]!=[eid,0,0]: return None,"alternate or mismatched NPC template"
        elif number(raw,"id",MAX_ID)!=eid: return None,"mismatched object template"
        # Prefer an exact supported area, but refuse conflicting supported
        # area/zone mappings rather than choose by rectangle size.
        if area in OUTDOOR and zone in OUTDOOR and area!=zone: return None,"conflicting stored map areas"
        selected=area if area in OUTDOOR else zone
        if selected not in OUTDOOR: return None,"unsupported stored map area"
        matches=[p for p in spawn.get("mapCandidates",[]) if p.get("areaId")==selected and p.get("questieMapStatus")=="candidate only"]
        if len(matches)!=1: return None,"no unique stored-area rectangle match"
        point=matches[0];ui,physical,width,height,left,top=OUTDOOR[selected]
        if number(raw,"map",65535)!=physical or point.get("uiMapID")!=ui: return None,"physical map mismatch"
        x=(left-float(raw["position_y"]))/width*100;y=(top-float(raw["position_x"]))/height*100
        if not all(math.isfinite(v) for v in (x,y,float(raw["position_z"]))) or not (0<x<100 and 0<y<100): return None,"invalid or boundary coordinates"
        if max(abs(x-float(point["questiePercentX"])),abs(y-float(point["questiePercentY"])))>0.000001: return None,"coordinate candidate mismatch"
        dx=abs(float(point["mapPercentX"])-x);dy=abs(float(point["mapPercentY"])-y)
        if not all(math.isfinite(v) and v<=0.05 for v in (dx,dy)): return None,"DBC and client rectangle discrepancy"
        # Codec floors 12-bit values; (0,0) is an instance sentinel.
        px,py=math.floor(x*40.90),math.floor(y*40.90)
        if not (0<=px<=4095 and 0<=py<=4095) or (px,py)==(0,0): return None,"unsupported codec position"
        return {"guid":guid,"areaId":selected,"uiMapID":ui,"percentX":round(x,6),"percentY":round(y,6),
                "codecX":px,"codecY":py,"rawSha256":evidence_hash(raw),"dbcSha256":evidence["sha256"],
                "storedZoneId":zone,"storedAreaId":area,"status":"static proposal; native verification pending"},None
    except (KeyError,TypeError,ValueError,OverflowError,AttributeError): return None,"invalid source evidence"

def proposals(record,entity,client):
    """Never remove/replace existing points; proposal is bound to old list."""
    points=client["points"];output=[];unresolved=[]
    if not client["exists"]: return {"status":"missing compiled entity; dedicated entity review required","proposedAppend":[],"unresolved":[],"markerApproval":False}
    for spawn in entity.get("spawns",[]):
        value,reason=candidate(record,entity,spawn)
        if reason:
            unresolved.append({"guid":spawn.get("raw",{}).get("guid"),"reason":reason});continue
        zone,x,y=value["areaId"],value["percentX"],value["percentY"]
        # Existing decoded point within one codec step: retain it unchanged.
        if any(z==zone and 0<=a<=100 and 0<=b<=100 and max(abs(a-x),abs(b-y))<=1/40.90+0.000002 for z,a,b in points): continue
        key=(zone,value["codecX"],value["codecY"])
        if any((v["areaId"],v["codecX"],v["codecY"])==key for v in output):
            unresolved.append({"guid":value["guid"],"reason":"multiple source spawns share a proposed codec point"});continue
        output.append(value)
    return {"status":"pending static marker review","expectedOldPointsSha256":evidence_hash([list(p) for p in points]),
            "expectedOldPoints":[list(p) for p in points],"proposedAppend":output,"unresolved":unresolved,
            "markerApproval":False,"nativeValidation":"pending"}
