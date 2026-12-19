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
    print(f"NQ_MANAGER_REAL_EFFECTIVE_INDEX_PASS records={len(names)} hidden={len(hidden)}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply the local successful M0 log.")
    main(sys.argv[1])
