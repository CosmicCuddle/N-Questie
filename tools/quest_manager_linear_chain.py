"""Plan simple closed quest chains from the same read-only world snapshot.

The pinned core builds positive predecessors from PrevQuestID and reverse
NextQuestID. Questie preQuestSingle accepts completed prerequisites.
RewardNextQuest, negative predecessors, exclusive groups and breadcrumbs
are different rules and must not be translated by this adapter.
No database access, client writes, or installation approval.
"""
from quest_manager_review import MAX_ID, MAX_BATCH, EXCLUDED, ReviewError
from quest_manager_ordinary import PROTECTED, integer

FIELDS=("PrevQuestID","NextQuestID")
SCOPE="observed direct raw link fields only"

def plan(records, compiled_ids, hidden_ids):
    """Return new-quest prerequisite fields for a completely selected chain.

    Require each endpoint to be newly imported, both endpoint evidence lists
    to agree, and every observed direct edge to match source/addon fields.
    No changes to inherited records or established custom rules.
    """
    if not 1<=len(records)<=MAX_BATCH:
        raise ReviewError("Select one complete ordinary chain, up to 100 quests.")
    by_id={}
    forbidden=set(compiled_ids)|set(hidden_ids)|PROTECTED|EXCLUDED
    for row in records:
        qid=row.get("id")
        if type(qid) is not int or not 1<=qid<=MAX_ID or qid in by_id or qid in forbidden or row.get("status")!="Review required":
            raise ReviewError("Chain includes an existing, protected, missing or duplicate quest.")
        src,addon=row.get("source"),row.get("addon")
        if not isinstance(src,dict) or not isinstance(addon,dict) or integer(src,"ID",1,MAX_ID)!=qid or integer(addon,"ID",1,MAX_ID)!=qid:
            raise ReviewError("Incomplete chain source identity.")
        # Existing ordinary adapter will check all remaining objective, source,
        # condition and eligibility fields before generation.
        for key in ("Flags","RewardNextQuest"):
            integer(src,key,0,0)
        for key in ("ExclusiveGroup","SpecialFlags"):
            integer(addon,key,0,0)
        by_id[qid]=row
    raw_edges=set()
    observed={}
    for qid,row in by_id.items():
        for field in FIELDS:
            value=integer(row["addon"],field,0,MAX_ID)
            if value:
                if value not in by_id or value==qid:
                    raise ReviewError("Chain endpoint not in selected new quests.")
                raw_edges.add((qid,field,value))
        evidence=row.get("chainEvidence")
        if not isinstance(evidence,dict) or evidence.get("scope")!=SCOPE or evidence.get("eligibility")!="unverified" or not isinstance(evidence.get("links"),list):
            raise ReviewError("Read the complete linked chain from one database snapshot.")
        observed[qid]=set()
        for link in evidence["links"]:
            if not isinstance(link,dict):
                raise ReviewError("Invalid chain evidence.")
            q,field,v=link.get("sourceQuest"),link.get("field"),link.get("rawValue")
            if (type(q) is not int or q not in by_id or field not in FIELDS
                or type(v) is not int or v not in by_id or v==q
                or qid not in (q,v) or link.get("targetQuest")!=v
                or link.get("protectedEndpoint") is not False):
                raise ReviewError("Unsupported, protected or incomplete linked quest evidence.")
            edge=(q,field,v)
            if edge in observed[qid]:
                raise ReviewError("Duplicate chain evidence.")
            observed[qid].add(edge)
    for qid in by_id:
        if observed[qid]!={edge for edge in raw_edges if qid in (edge[0],edge[2])}:
            raise ReviewError("Chain snapshot evidence differs from selected source fields.")
    predecessors={q:set() for q in by_id}
    successors={q:set() for q in by_id}
    for q,field,v in raw_edges:
        before,after=(v,q) if field=="PrevQuestID" else (q,v)
        predecessors[after].add(before)
        successors[before].add(after)
    if any(len(v)>1 for v in (*predecessors.values(),*successors.values())):
        raise ReviewError("Branching or alternative chain prerequisites require dedicated support.")
    if not raw_edges:
        return {}
    # Reject cycles, including components with no root.
    visited=set()
    for q in by_id:
        if predecessors[q]:continue
        while q is not None:
            if q in visited:raise ReviewError("Cyclic quest chain.")
            visited.add(q)
            q=next(iter(successors[q]),None)
    if visited!=set(by_id):
        raise ReviewError("Cyclic quest chain.")
    # Only the completion requirement is translated. NextQuestID is not
    # RewardNextQuest and must not be emitted as nextQuestInChain.
    return {q:{"preQuestSingle":sorted(p)} for q,p in sorted(predecessors.items()) if p}
