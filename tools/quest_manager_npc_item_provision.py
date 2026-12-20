"""Bounded missing NPC and objective-item provisioning, using the existing loader.
Only ordinary direct NPCs and objective items with bounded ungrouped static
NPC/object loot paths from compiled owners are supported. No vendor/script
loot or existing item source mutation. Native availability remains unverified.
"""
from quest_manager_marker_candidates import candidate
from quest_manager_generate import lua_title
from quest_manager_ordinary import integer
from quest_manager_review import MAX_ID, ReviewError
from quest_manager_object_provision import expected_points
from quest_manager_loot import FIELDS as LOOT_FIELDS, MAX_DEPTH
import math

NPC_DIRECT=("startedByNpcs","finishedByNpcs","killNpcs")

def verify_loot_path(link, table, lootid, eid):
    """Validate a possible static source, not its actual drop probability."""
    path=link.get("path")
    if (link.get("scope")!="possible-static-loot" or link.get("lootTemplate")!=lootid
        or not isinstance(path,list) or not 1<=len(path)<=MAX_DEPTH+1):
        raise ReviewError("Missing or unsupported static loot path.")
    seen=set()
    expected=lootid
    for index,step in enumerate(path):
        last=index==len(path)-1
        expected_table=table if index==0 else "reference_loot_template"
        if not isinstance(step,dict) or step.get("table")!=expected_table:
            raise ReviewError("Unexpected loot path table.")
        source=step.get("row")
        if not isinstance(source,dict) or set(source)!=set(LOOT_FIELDS):
            raise ReviewError("Incomplete loot path row.")
        entry=integer(source,"Entry",1,MAX_ID)
        if entry!=expected or (expected_table,entry) in seen:
            raise ReviewError("Broken or cyclic loot path.")
        seen.add((expected_table,entry))
        for field,lo,hi in (("LootMode",1,1),("GroupId",0,0),("MinCount",1,255),("MaxCount",1,255),("QuestRequired",0,1)):
            integer(source,field,lo,hi)
        low=integer(source,"MinCount",1,255)
        high=integer(source,"MaxCount",1,255)
        try:chance=float(source["Chance"])
        except (KeyError,TypeError,ValueError):raise ReviewError("Invalid loot chance.") from None
        if not math.isfinite(chance) or not 0.000001<=chance<=100 or low>high:
            raise ReviewError("Unsupported static loot chance or quantity.")
        reference=integer(source,"Reference",-MAX_ID,MAX_ID)
        if last:
            if reference or integer(source,"Item",1,MAX_ID)!=eid:
                raise ReviewError("Loot path does not end at the requested item.")
        else:
            # Reference count is a multiplicator in the pinned core.
            # Only accept equal counts and no ignored quest-required flag.
            if not reference or low!=high or integer(source,"QuestRequired",0,1)!=0:
                raise ReviewError("Unsupported reference loot row.")
            integer(source,"Item",0,MAX_ID)
            expected=abs(reference)


def prepare(records,rows,compiled):
    npcs={};items={}
    for record in records:
        data=rows[record["id"]]
        direct={eid for field in NPC_DIRECT for eid in data.get(field,[])}
        deps={(e["type"],e["id"]):e for e in record.get("dependencies",[])}
        for (kind,eid),entity in deps.items():
            if compiled[kind,eid]["exists"] or kind=="gameobject":continue
            template=entity.get("template")
            if not isinstance(template,dict) or integer(template,"entry",1,MAX_ID)!=eid:
                raise ReviewError("Missing source template identity.")
            name=template.get("name");lua_title(name)
            if kind=="npc":
                if eid not in direct:raise ReviewError("Missing indirect NPC needs dedicated source review.")
                values={field:integer(template,key,lo,hi) for field,key,lo,hi in (
                    ("minLevel","minlevel",1,255),("maxLevel","maxlevel",1,255),
                    ("rank","rank",0,4),("factionID","faction",1,65535),("npcFlags","npcflag",0,4294967295))}
                if values["minLevel"]>values["maxLevel"]:raise ReviewError("Invalid NPC level range.")
                evidence=[]
                for spawn in entity.get("spawns",[]):
                    point,reason=candidate(record,entity,spawn)
                    if reason:raise ReviewError(f"NPC {eid}: {reason}. No source generated.")
                    evidence.append(point)
                points=sorted((p["areaId"],p["codecX"],p["codecY"]) for p in evidence)
                zones={p[0] for p in points}
                if not points or len(points)>10000 or len(set(points))!=len(points) or len(zones)!=1:
                    raise ReviewError("Missing NPC requires complete unique single-area static spawns.")
                result={"id":eid,"name":name,"zoneID":next(iter(zones)),**values,
                        "points":points,"evidence":sorted(evidence,key=lambda p:p["guid"])}
                target=npcs
            elif kind=="item":
                if eid not in data.get("itemObjectives",[]):raise ReviewError("Missing indirect item requires dedicated review.")
                if integer(template,"startquest",0,0)!=0:raise ReviewError("Item-start quest requires dedicated review.")
                values={"class":integer(template,"class",0,255),"subClass":integer(template,"subclass",0,255)}
                evidence=[r for r in record.get("lootEvidence",[]) if r.get("item")==eid]
                if len(evidence)!=1 or not evidence[0].get("candidates"):
                    raise ReviewError("Missing item requires complete direct loot evidence.")
                owners={"npc":set(),"gameobject":set()}
                for link in evidence[0]["candidates"]:
                    owner=link.get("owner") or {};oid=owner.get("id")
                    owner_kind=owner.get("type")
                    if owner_kind not in owners or type(oid) is not int or not compiled.get((owner_kind,oid),{}).get("exists"):
                        raise ReviewError("Missing item requires already compiled NPC or gameobject loot owners.")
                    table={"npc":"creature_loot_template","gameobject":"gameobject_loot_template"}[owner_kind]
                    owner_template=deps.get((owner_kind,oid),{}).get("template",{})
                    if integer(owner_template,"entry",1,MAX_ID)!=oid:
                        raise ReviewError("Loot owner template identity differs.")
                    if owner_kind=="gameobject" and integer(owner_template,"type",0,255) not in (3,25):
                        raise ReviewError("Unsupported gameobject loot owner type.")
                    lootid=integer(owner_template,"lootid" if owner_kind=="npc" else "Data1",1,MAX_ID)
                    verify_loot_path(link,table,lootid,eid)
                    owners[owner_kind].add(oid)
                if not any(owners.values()) or sum(map(len,owners.values()))>255:raise ReviewError("Missing item loot owner limit.")
                result={"id":eid,"name":name,**values,"npcDrops":sorted(owners["npc"]),"objectDrops":sorted(owners["gameobject"])}
                target=items
            else:raise ReviewError("Unsupported missing source type.")
            if eid in target and target[eid]!=result:raise ReviewError("Conflicting shared missing source evidence.")
            target[eid]=result
    if len(npcs)+len(items)>100 or sum(len(p["points"]) for p in npcs.values())>10000:
        raise ReviewError("Missing NPC/item source batch limit.")
    return [npcs[i] for i in sorted(npcs)],[items[i] for i in sorted(items)]

def generate(npcs,items):
    lines=["","-- ISOLATED NPC/item source provisioning.","do","local custom=assert(NQuestieCustomQuestData)",
           "assert(type(custom.sources)=='table' and type(custom.sources.npcs)=='table' and type(custom.sources.items)=='table')"]
    for p in npcs:
        eid=p["id"];zone=p["zoneID"]
        coords=",".join("{%.12f,%.12f}"%((a+0.5)/40.90,(b+0.5)/40.90) for z,a,b in p["points"])
        fields=",".join(f"{key}={p[key]}" for key in ("minLevel","maxLevel","rank","factionID","npcFlags","zoneID"))
        lines.extend([f"assert(custom.sources.npcs[{eid}]==nil,'custom NPC collision')",
                      f"custom.sources.npcs[{eid}]={{name={lua_title(p['name'])},{fields},spawns={{[{zone}]={{{coords}}}}}}}"])
    for p in items:
        eid=p["id"]
        drops="".join(","+key+"={"+",".join(map(str,p[key]))+"}" for key in ("npcDrops","objectDrops") if p[key])
        lines.extend([f"assert(custom.sources.items[{eid}]==nil,'custom item collision')",
                      f"custom.sources.items[{eid}]={{name={lua_title(p['name'])},class={p['class']},subClass={p['subClass']}{drops}}}"])
    return chr(10).join(lines+["end",""])

def checks(npcs,items):
    lines=[]
    for kind,rows,fields in (("NPC",npcs,("minLevel","maxLevel","rank","factionID","npcFlags","zoneID")),
                             ("Item",items,("class","subClass"))):
        for p in rows:
            query=f"QuestieDB.Query{kind}Single"
            assertions=[f"{query}({p['id']},'name')=={lua_title(p['name'])}"]
            assertions.extend(f"{query}({p['id']},'{key}')=={p[key]}" for key in fields)
            lines.append("        assert("+" and ".join(assertions)+", 'compiled source metadata mismatch')")
    return chr(10).join(lines)
