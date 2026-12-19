"""Integration against the actual successful M0 public compiled database log.
No private world records or generated addon installation.
"""
import hashlib
import sys
import tempfile
from pathlib import Path
from quest_manager_effective_titles import read_index, verify_titles
from quest_manager_editor import Drafts, original, ReviewError, FIELDS, TEXT_FIELDS
from quest_manager_generate import save, RESERVED
from quest_manager_review import EXCLUDED
from quest_manager_objective_review import review

def reviewed(qid, title):
    source = {f: 0 for f in FIELDS if f not in TEXT_FIELDS}
    source.update(ID=qid, LogTitle=title, LogDescription="Synthetic world fixture only")
    return {"id": qid, "status": "Review required", "source": source}

def refuse(fn):
    try:
        fn()
    except ReviewError:
        return
    raise AssertionError("Expected refusal")

def main(log):
    names, hidden, digest = read_index(log)
    assert len(names) >= 9000 and len(hidden) >= 1000
    assert names[6] == "Bounty on Garrick Padfoot" and 6 not in hidden
    assert hidden.issubset(names)
    assert digest == hashlib.sha256(Path(log).read_bytes()).hexdigest()
    row = reviewed(6, names[6])
    drafts = Drafts()
    drafts.put(row, dict(original(row), LogTitle="Synthetic review candidate"))
    assert verify_titles([row], drafts, log) == digest
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "review.nqcandidate.lua"
        save(target, [row], drafts, log)
        content = target.read_text(encoding="ascii")
        assert content.startswith("-- User-selected M0 evidence SHA256: " + digest)
        assert "[6]" in content and "Synthetic review candidate" in content
        assert "RegisterCorrection" not in content
        mismatch = reviewed(6, "Synthetic mismatched original")
        changed = Drafts()
        changed.put(mismatch, dict(original(mismatch), LogTitle="Synthetic candidate"))
        refused = Path(directory) / "refused.nqcandidate.lua"
        refuse(lambda: save(refused, [mismatch], changed, log))
        assert not refused.exists()
        hid = next(i for i in sorted(hidden) if i not in RESERVED and i not in EXCLUDED and names[i])
        hidden_row = reviewed(hid, names[hid])
        changed = Drafts()
        changed.put(hidden_row, dict(original(hidden_row), LogTitle="Synthetic candidate"))
        refuse(lambda: save(refused, [hidden_row], changed, log))
        assert not refused.exists()
    # Actual compiled, already-reviewed 1203 item target. Source rows here
    # are synthetic comparison fixtures, never a private world export.
    item_row = reviewed(1203, names[1203])
    item_row["source"].update(RequiredItemId1=3853, RequiredItemCount1=1)
    item_drafts = Drafts()
    item_drafts.put(item_row, dict(original(item_row), RequiredItemId1=33110))
    report = review([item_row], item_drafts, log)
    item = report["records"][0]
    assert report["evidenceSha256"] == digest and not report["generationApproved"]
    assert item["originalComparison"]["item"]["effectiveIds"] == [3853]
    assert item["originalComparison"]["item"]["status"] == "Ordered direct IDs match"
    assert item["draftComparison"]["item"]["status"] == "Direct IDs differ - review required"
    assert item["unobservedTemplates"] == [{"type": "item", "id": 33110}]
    # Existing public kill-credit fixture; do not collapse its group into
    # a normal creature objective or assume a native credit relationship.
    credit_row = reviewed(2784, names[2784])
    credit_row["source"].update(RequiredNpcOrGo1=7572, RequiredNpcOrGoCount1=1)
    credit_drafts = Drafts()
    credit_drafts.put(credit_row, dict(original(credit_row), RequiredNpcOrGoCount1=2))
    credit = review([credit_row], credit_drafts, log)["records"][0]
    assert credit["effectiveComplexObjectives"]["killCredit"] == "7572:7572"
    assert credit["draftComparison"]["npc-credit"]["effectiveIds"] == []
    assert not credit["generationApproved"]
    print("NQ_MANAGER_REAL_OBJECTIVE_REVIEW_PASS item=1203 credit=2784")
    print(f"NQ_MANAGER_REAL_EFFECTIVE_INDEX_PASS records={len(names)} hidden={len(hidden)}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply the local successful M0 log.")
    main(sys.argv[1])
