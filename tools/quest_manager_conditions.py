"""Selected raw quest-offer conditions, not a character eligibility evaluator.

Pinned Core a7e2b9a ConditionMgr.h, ConditionMgr.cpp and conditions.sql.
Only source type 19 is selected. Preserve ElseGroup and negation; do not
flatten OR groups into a conjunction or infer missing/indirect eligibility.
"""
from collections import defaultdict
from quest_manager_review import ReviewError

FIELDS = ("SourceTypeOrReferenceId", "SourceGroup", "SourceEntry", "SourceId", "ElseGroup", "ConditionTypeOrReference", "ConditionTarget", "ConditionValue1", "ConditionValue2", "ConditionValue3", "NegativeCondition", "ErrorType", "ErrorTextId", "ScriptName")
QUEST_AVAILABLE = 19
IP_MARKERS = range(66001, 66019)
MAX_ROWS = 2000


def collect_conditions(records, query):
    active = {r["id"]: r for r in records if r["status"] == "Review required"}
    if not active:
        return records
    cols = ",".join(chr(96) + f + chr(96) for f in FIELDS)
    placeholders = ",".join(["%s"] * len(active))
    sql = (f"SELECT {cols} FROM conditions WHERE SourceTypeOrReferenceId=%s "
           f"AND SourceEntry IN ({placeholders}) LIMIT {MAX_ROWS+1}")
    rows = query(sql, (QUEST_AVAILABLE, *sorted(active)))
    if len(rows) > MAX_ROWS:
        raise ReviewError("Too many selected quest conditions; choose fewer quests.")
    grouped = defaultdict(list)
    for row in rows:
        if set(row) != set(FIELDS):
            raise ReviewError("Unsupported selected condition schema.")
        try:
            values = {k: int(row[k]) for k in FIELDS if k != "ScriptName"}
            values["ScriptName"] = row["ScriptName"]
        except (TypeError, ValueError, OverflowError):
            raise ReviewError("Invalid quest condition fields.") from None
        qid = values["SourceEntry"]
        if (values["SourceTypeOrReferenceId"] != QUEST_AVAILABLE or qid not in active
                or not isinstance(values["ScriptName"], str)
                or values["ElseGroup"] < 0 or values["NegativeCondition"] not in (0, 1)):
            raise ReviewError("Invalid or out-of-scope quest condition.")
        typ = values["ConditionTypeOrReference"]
        evidence = {"raw": values, "interpretation": "requires review"}
        if typ < 0:
            evidence["interpretation"] = "reference template unresolved"
        elif (typ == 8 and values["ConditionValue1"] in IP_MARKERS
              and not any(values[k] for k in ("SourceGroup", "SourceId", "ConditionTarget",
                                              "ConditionValue2", "ConditionValue3", "ErrorType",
                                              "ErrorTextId", "ScriptName"))):
            evidence["interpretation"] = "exact IP reward predicate (not evaluated)"
            evidence["progressionQuestId"] = values["ConditionValue1"]
            evidence["rewardedRequired"] = not bool(values["NegativeCondition"])
        grouped[qid].append(evidence)
    for qid, record in active.items():
        rules = sorted(grouped[qid], key=lambda e: tuple(e["raw"][k] for k in FIELDS))
        record["conditionEvidence"] = {
            "scope": "direct quest-offer source type 19 only",
            "status": "Review required" if rules else "No direct rows observed",
            "rows": rules, "eligibility": "unverified"}
        record["issues"].append("Direct quest-offer condition rows are evidence only; references, scripts, alternative groups, indirect restrictions and character state are not evaluated.")
    return records
