"""Read-only objective comparison; never converts a draft into an approved patch."""
from collections import Counter
import re
from quest_manager_effective_titles import read_index
from quest_manager_draft_file import bundle
from quest_manager_editor import draft, original, SLOTS
from quest_manager_review import MAX_ID, ReviewError

KINDS = ("npc-credit", "gameobject", "item")

def direct_ids(text):
    if text == "-":
        return []
    if not re.fullmatch(r"[0-9]{1,8}(?:,[0-9]{1,8})*", text):
        raise ReviewError("Unsupported effective objective list.")
    ids = [int(x) for x in text.split(",")]
    if len(ids) > 255 or any(not 1 <= x <= MAX_ID for x in ids):
        raise ReviewError("Invalid effective objective ID.")
    return ids

def compare(fields, effective):
    grouped = {k: [] for k in KINDS}
    for kind, entry, count in SLOTS:
        value = fields[entry]
        quantity = fields[count]
        if not value and not quantity:
            continue
        if (not value or not 1 <= abs(value) <= MAX_ID or not 1 <= quantity <= 65535
                or (kind == "item" and value < 0)):
            raise ReviewError("Invalid objective slot in comparison.")
        category = "item" if kind == "item" else ("gameobject" if value < 0 else "npc-credit")
        grouped[category].append({"id": abs(value), "count": quantity, "slot": int(entry[-1])})
    result = {}
    for k in KINDS:
        ordered = [v["id"] for v in grouped[k]]
        actual = effective[k]
        if ordered == actual:
            status = "Ordered direct IDs match"
        elif Counter(ordered) == Counter(actual):
            status = "Order differs - review required"
        else:
            status = "Direct IDs differ - review required"
        result[k] = {"proposed": grouped[k], "effectiveIds": actual, "status": status}
    return result

def review(records, drafts, path):
    names, hidden, digest, structural = read_index(path, structure=True)
    by_id = {r["id"]: r for r in records}
    result = []
    for entry in bundle(records, drafts)["drafts"]:
        qid = entry["id"]
        row = by_id[qid]
        candidate = draft(row, entry["fields"])
        item = {"id": qid, "sourceSha256": entry["sourceSha256"],
                "generationApproved": False, "eligibility": "unverified",
                "quantityEvidence": "Client quest log supplies counts; effective IDs do not verify quantities."}
        if qid in hidden or qid not in names or names[qid] != original(row)["LogTitle"]:
            item["status"] = "Hidden, missing or mismatched source title - blocked"
            result.append(item)
            continue
        cols = structural[qid]
        # Structural index positions 4..6 are ordinary objective IDs.
        # Remaining categories are deliberately not flattened into direct IDs.
        effective = dict(zip(KINDS, (direct_ids(cols[i]) for i in (2, 3, 4))))
        item["effectiveComplexObjectives"] = {"reputation": cols[5], "killCredit": cols[6],
                                               "spell": cols[7], "trigger": cols[18], "extra": cols[19]}
        item["originalComparison"] = compare(original(row), effective)
        item["draftComparison"] = compare(candidate["fields"], effective)
        observed = {(d.get("type"), d.get("id")) for d in row.get("dependencies", [])
                    if isinstance(d.get("template"), dict)}
        item["unobservedTemplates"] = [{"type": o["type"], "id": o["id"]}
            for o in candidate["proposedObjectives"]
            if ("npc" if o["type"] == "npc-credit" else o["type"], o["id"]) not in observed]
        item["status"] = "Review only - no objective generation approval"
        item["limitations"] = ["Direct ID comparison is not proof of scripted credit or live ordering.",
                               "Loot, map, conditions, progression and new dependencies require verification."]
        result.append(item)
    return {"evidenceSha256": digest, "records": result, "generationApproved": False}

def format_report(report):
    """Readable presentation only; never use formatted text as evidence."""
    labels = {"npc-credit": "NPC credit", "gameobject": "Gameobject", "item": "Item"}
    lines = ["OBJECTIVE COMPATIBILITY REVIEW", "",
             "Read-only comparison. Nothing is approved for generation.",
             "The selected validation log is not authenticated.", ""]
    for row in report["records"]:
        lines.extend([f"Quest {row['id']} — {row['status']}", ""])
        if "draftComparison" not in row:
            continue
        for kind, label in labels.items():
            old = row["originalComparison"][kind]
            new = row["draftComparison"][kind]
            if not (old["proposed"] or new["proposed"] or new["effectiveIds"]):
                continue
            def slots(values):
                return ", ".join(f"{v['id']} × {v['count']} (slot {v['slot']})" for v in values) or "None"
            lines.extend([label,
                          "  Original: " + slots(old["proposed"]),
                          "  Draft: " + slots(new["proposed"]),
                          "  Compiled IDs: " + (", ".join(map(str, new["effectiveIds"])) or "None"),
                          "  Original: " + old["status"],
                          "  Draft: " + new["status"], ""])
        complex_fields = row["effectiveComplexObjectives"]
        for field, value in complex_fields.items():
            if value not in ("-", "0"):
                lines.append(f"Complex {field} evidence: {value} (manual review)")
        for value in row["unobservedTemplates"]:
            lines.append(f"Template not observed in original review: {value['type']} {value['id']}")
        lines.extend(["", row["quantityEvidence"], *row["limitations"], ""])
    lines.extend(["Selected log SHA256:", report["evidenceSha256"]])
    return chr(10).join(lines)
