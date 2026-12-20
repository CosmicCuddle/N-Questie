"""Convert ordinary single-kind reviewed quests to inert loader candidates.
Not approval, eligibility, verified map evidence, or an installable package.
Use the existing loader/compiler to validate in isolated staging.
"""
from pathlib import Path
import re
from quest_manager_review import ReviewError, MAX_ID, QUEST_FIELDS, ADDON_FIELDS
from quest_manager_editor import original, draft, SLOTS
from quest_manager_generate import lua_title, RESERVED
from quest_manager_draft_file import fingerprint
from quest_manager_effective_titles import read_index
from quest_manager_backup import publish

SUFFIX = ".nqordinary.lua"
PROTECTED = RESERVED | {1207, 1208, 1209, 1203, 91100} | set(range(91000, 91009))

def integer(row, key, lo, hi):
    value = row.get(key)
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,10}", value):
        value = int(value)
    if type(value) is not int or not lo <= value <= hi:
        raise ReviewError(f"Unsupported or missing ordinary quest field: {key}")
    return value

def convert(row):
    """Single-record conversion never accepts linked quest data."""
    return _convert(row)


def _convert(row, chain_fields=None):
    qid = row["id"]
    if qid in PROTECTED:
        raise ReviewError(f"Quest {qid} requires its established dedicated path.")
    if chain_fields is None and row.get("chainEvidence",{}).get("links"):
        raise ReviewError("Linked quest requires dedicated chain review before ordinary generation.")
    fields = original(row)
    draft(row, fields)
    src, addon = row["source"], row.get("addon")
    if not set(QUEST_FIELDS).issubset(src) or not isinstance(addon, dict) or not set(ADDON_FIELDS).issubset(addon):
        raise ReviewError("Complete selected source and addon fields required.")
    if integer(addon, "ID", 1, MAX_ID) != qid:
        raise ReviewError("Source addon identity mismatch.")
    # Only simple zero-flag source rows for this initial adapter. No guessed
    # flag, chain, provided-item or advanced condition translation.
    for key in ("Flags", "StartItem", "RewardNextQuest", *(f"ItemDrop{i}" for i in range(1,5))):
        integer(src, key, 0, 0)
    for key in ("MaxLevel", "ExclusiveGroup", "ProvidedItemCount", "SpecialFlags"):
        integer(addon, key, 0, 0)
    for key in ("PrevQuestID","NextQuestID"):
        integer(addon,key,0,0 if chain_fields is None else MAX_ID)
    evidence = row.get("conditionEvidence")
    if not isinstance(evidence, dict) or evidence.get("scope") != "direct quest-offer source type 19 only" or evidence.get("status") != "No direct rows observed" or evidence.get("rows") != []:
        raise ReviewError("Direct condition evidence missing or requires a dedicated rule review.")
    dependencies = {}
    for entity in row.get("dependencies", []):
        kind, eid = entity.get("type"), entity.get("id")
        if kind not in ("npc", "item", "gameobject") or type(eid) is not int or not 1 <= eid <= MAX_ID or (kind,eid) in dependencies:
            raise ReviewError("Invalid or duplicate dependency.")
        dependencies[kind,eid] = entity
    def observed(kind, eid):
        entity = dependencies.get((kind,eid), {})
        template = entity.get("template")
        if not isinstance(template, dict) or integer(template, "entry", 1, MAX_ID) != eid:
            raise ReviewError(f"Missing supporting {kind} template {eid}.")
        if kind != "item" and not any(isinstance(s.get("raw"), dict) for s in entity.get("spawns", [])):
            raise ReviewError(f"No observed physical spawn for {kind} {eid}; scripted credit requires review.")
    data = {"name": fields["LogTitle"], "requiredLevel": integer(src,"MinLevel",0,255),
            "questLevel": integer(src,"QuestLevel",1,32767), "zoneOrSort": integer(src,"QuestSortID",-32767,32767),
            "requiredRaces": integer(src,"AllowableRaces",0,65535),
            "requiredClasses": integer(addon,"AllowableClasses",0,65535), "questFlags": 0, "specialFlags": 0}
    if chain_fields is not None:
        data.update(chain_fields)
    lua_title(data["name"])
    for direction, label in (("starts","startedBy"), ("ends","finishedBy")):
        links = row.get("relationships", {}).get(direction, [])
        if not links:
            raise ReviewError("Missing ordinary starter or finisher.")
        for link in links:
            kind, eid = link.get("type"), link.get("id")
            if kind not in ("npc","gameobject") or type(eid) is not int:
                raise ReviewError("Item/scripted starters require dedicated review.")
            observed(kind,eid)
            key = label + ("Npcs" if kind == "npc" else "GameObjects")
            group = data.setdefault(key, [])
            if eid in group or len(group) >= 255:
                raise ReviewError("Duplicate or excessive relationship IDs.")
            group.append(eid)
    objectives = []
    for kind, entry, count in SLOTS:
        eid, qty = fields[entry], fields[count]
        if not eid:
            continue
        kind = "item" if kind == "item" else ("gameobject" if eid < 0 else "npc")
        eid = abs(eid)
        observed(kind,eid)
        key = {"npc":"killNpcs","gameobject":"objectObjectives","item":"itemObjectives"}[kind]
        group = data.setdefault(key, [])
        if eid in group:
            raise ReviewError("Duplicate objective ID requires manual review.")
        group.append(eid)
        objectives.append({"type":kind,"id":eid,"count":qty,"sourceSlot":int(entry[-1])})
        if kind == "item":
            owners = [c.get("owner") for r in row.get("lootEvidence", []) if r.get("item")==eid for c in r.get("candidates", [])]
            if not owners or any(not isinstance(o,dict) or o.get("type") not in ("npc","gameobject") for o in owners):
                raise ReviewError("Item sources unresolved; ordinary loot evidence required.")
            for owner in owners:
                observed(owner["type"],owner["id"])
    if sum(key in data for key in ("killNpcs","objectObjectives","itemObjectives")) != 1:
        raise ReviewError("Only one ordinary objective category per candidate; mixed or empty requires review.")
    return data, objectives

def linked_ids(records):
    """Mark linked imported IDs, including endpoints with incomplete evidence."""
    selected={r["id"] for r in records}
    linked=set()
    for row in records:
        qid=row["id"]
        evidence=row.get("chainEvidence")
        links=evidence.get("links",[]) if isinstance(evidence,dict) else []
        for source,fields in ((row.get("addon"),("PrevQuestID","NextQuestID")),
                              (row.get("source"),("RewardNextQuest",))):
            if not isinstance(source,dict):continue
            for field in fields:
                value=source.get(field,0)
                if value in (0,"0"):continue
                linked.add(qid)
                try:
                    target=abs(integer(source,field,-MAX_ID,MAX_ID))
                except ReviewError:continue
                if target in selected:linked.add(target)
        if not isinstance(links,list):
            linked.add(qid);continue
        for link in links:
            linked.add(qid)
            if isinstance(link,dict):
                for key in ("sourceQuest","targetQuest"):
                    target=link.get(key)
                    if type(target) is int and target in selected:linked.add(target)
    return linked


def linked_components(records):
    """Partition observed links without interpreting them as prerequisites.

    Unsupported or incomplete relationships still connect their selected
    endpoints. Only the complete component may proceed to chain validation.
    """
    linked=linked_ids(records)
    adjacent={qid:set() for qid in linked}
    def connect(a,b):
        if type(a) is int and type(b) is int and a in adjacent and b in adjacent:
            adjacent[a].add(b);adjacent[b].add(a)
    for row in records:
        qid=row["id"]
        if qid not in linked:continue
        for source,fields in ((row.get("addon"),("PrevQuestID","NextQuestID")),
                              (row.get("source"),("RewardNextQuest",))):
            if not isinstance(source,dict):continue
            for field in fields:
                try:target=abs(integer(source,field,-MAX_ID,MAX_ID))
                except ReviewError:continue
                connect(qid,target)
        evidence=row.get("chainEvidence")
        links=evidence.get("links",[]) if isinstance(evidence,dict) else []
        if not isinstance(links,list):continue
        for link in links:
            if not isinstance(link,dict):continue
            connect(qid,link.get("sourceQuest"))
            connect(qid,link.get("targetQuest"))
            value=link.get("rawValue")
            if type(value) is int:connect(qid,abs(value))
    pending=set(linked)
    components=[]
    while pending:
        stack=[min(pending)];component=set()
        while stack:
            qid=stack.pop()
            if qid in component:continue
            component.add(qid)
            stack.extend(adjacent[qid]-component)
        pending-=component
        components.append([r for r in records if r["id"] in component])
    return components


def convert_batch(records, names, hidden):
    """Recompute the entire closed chain plan; never accept caller-supplied fields."""
    from quest_manager_linear_chain import plan
    linked=linked_ids(records)
    fields=plan([r for r in records if r["id"] in linked],names,hidden) if linked else {}
    return {r["id"]:_convert(r,fields.get(r["id"],{}) if r["id"] in linked else None) for r in records}


def generate(records, drafts, evidence_path):
    names, hidden, digest = read_index(evidence_path, include_absent=True)
    rows, report = {}, []
    if not 1 <= len(records) <= 100:
        raise ReviewError("Select up to 100 ordinary quest records.")
    converted=convert_batch(records,names,hidden)
    for row in records:
        if row.get("status") != "Review required":
            raise ReviewError("Select only reviewed ordinary quests; excluded or missing records cannot be emitted.")
        qid = row["id"]
        if qid in rows or qid in names or qid in hidden:
            raise ReviewError("Duplicate or already-present quest; dedicated correction review required.")
        if drafts.get(row):
            raise ReviewError("Ordinary additions currently use unmodified source values; proposed edits require separate review.")
        data, objectives = converted[qid]
        rows[qid] = data
        report.append({"id":qid,"sourceSha256":fingerprint(row),"objectives":objectives})
    if not 1 <= len(rows) <= 100:
        raise ReviewError("Select up to 100 ordinary quest records.")
    lines = ["-- Inactive N-Questie ordinary addition candidates; NOT approved for installation.",
             "-- Existing loader and compiler, map and eligibility evidence still required.",
             "-- Selected M0 evidence SHA256: "+digest, "return {"]
    for qid, data in sorted(rows.items()):
        lines.append(f"    [{qid}] = {{")
        for key, value in sorted(data.items()):
            token = lua_title(value) if isinstance(value,str) else ("{"+", ".join(map(str,value))+"}" if isinstance(value,list) else str(value))
            lines.append(f"        {key} = {token},")
        lines.append("    },")
    lines.append("}")
    return chr(10).join(lines)+chr(10), {"evidenceSha256":digest,"records":report,"generationApproved":False,
        "limitations":["No direct condition rows is not proof of eligibility.",
                       "NPC credit is a candidate kill only; scripts and native behaviour unverified.",
                       "Spawn evidence is not a verified marker; item drop and existing client source links must be checked.",
                       "Selected present/absent blacklist index checked; provenance and live progression remain unverified."]}

def save(path, records, drafts, evidence_path):
    target = Path(path)
    if not target.name.lower().endswith(SUFFIX):
        raise ReviewError("Choose a new .nqordinary.lua file.")
    lua, report = generate(records,drafts,evidence_path)
    publish(target, lua.encode("ascii"))
    return report
