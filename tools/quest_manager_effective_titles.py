"""Read the public effective 335 M0 structural index without executing Lua.
This is local, user-selected evidence, not authenticated provenance.
"""
import hashlib
import re
from pathlib import Path
from quest_manager_review import ReviewError, MAX_ID

MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 50000

def read_index(path, *, structure=False):
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if not data or len(data) > MAX_BYTES:
            raise ReviewError("Invalid or oversized effective validation log.")
        lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeError):
        raise ReviewError("Unable to read effective validation log.") from None
    names, hidden, header, hidden_count, done, hidden_done, passed = {}, set(), None, None, False, False, False
    structural = {}
    for raw in lines:
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw).strip()
        line = re.sub(r"^[0-9T:.+-]+Z\s+", "", line)
        if line.startswith("NQ_STAGE3_INDEX static_hidden_present "):
            m = re.fullmatch(r"NQ_STAGE3_INDEX static_hidden_present count=([0-9]+) ranges=([0-9]+)", line)
            if not m or hidden_count is not None:
                raise ReviewError("Invalid hidden quest index.")
            hidden_count = int(m[1])
            if hidden_count > MAX_ROWS:
                raise ReviewError("Oversized hidden quest index.")
        elif line.startswith("NQ_STAGE3_RANGES static_hidden_present "):
            if hidden_count is None or hidden_done:
                raise ReviewError("Unexpected hidden quest range.")
            for token in line.split(" ", 2)[2].split(","):
                m = re.fullmatch(r"([0-9]{1,8})(?:-([0-9]{1,8}))?", token)
                if not m:
                    raise ReviewError("Invalid hidden quest range.")
                lo, hi = int(m[1]), int(m[2] or m[1])
                if not 1 <= lo <= hi <= MAX_ID or hi-lo+1 > MAX_ROWS:
                    raise ReviewError("Invalid hidden quest range.")
                for qid in range(lo, hi+1):
                    if qid in hidden or len(hidden) >= hidden_count:
                        raise ReviewError("Duplicate or excessive hidden quest IDs.")
                    hidden.add(qid)
        elif line == "NQ_STAGE3_END static_hidden_present":
            if hidden_count is None or hidden_done or len(hidden) != hidden_count:
                raise ReviewError("Incomplete hidden quest index.")
            hidden_done = True
        elif line.startswith("NQ_STAGE3_STRUCT_INDEX "):
            m = re.fullmatch(r"NQ_STAGE3_STRUCT_INDEX count=([0-9]+) columns=22 version=1", line)
            if not m or header is not None or not hidden_done:
                raise ReviewError("Unsupported effective structural index.")
            header = int(m[1])
            if not 1 <= header <= MAX_ROWS:
                raise ReviewError("Invalid effective index size.")
        elif line.startswith("NQ_STAGE3_STRUCT "):
            m = re.fullmatch(r"NQ_STAGE3_STRUCT ([0-9]+) (.+)", line)
            if not m or header is None or done or int(m[1]) != len(names)+1:
                raise ReviewError("Missing or out-of-order effective index rows.")
            for row in m[2].split(";"):
                cols = row.split("|")
                if len(cols) != 22 or not re.fullmatch(r"[0-9]{1,8}", cols[0]):
                    raise ReviewError("Invalid effective quest row.")
                qid = int(cols[0])
                if not 1 <= qid <= MAX_ID or qid in names or len(names) >= header:
                    raise ReviewError("Duplicate or excessive effective quest IDs.")
                if structure:
                    structural[qid] = tuple(cols[2:])
                name = cols[1]
                if name == "-":
                    names[qid] = None
                else:
                    if not re.fullmatch(r"(?:[0-9a-f]{2}){1,255}", name):
                        raise ReviewError("Invalid effective quest name encoding.")
                    try:
                        names[qid] = bytes.fromhex(name).decode("utf-8")
                    except UnicodeError:
                        raise ReviewError("Invalid effective quest name encoding.") from None
        elif line.startswith("NQ_STAGE3_STRUCT_END "):
            if header is None or done or line != f"NQ_STAGE3_STRUCT_END count={header}" or len(names) != header:
                raise ReviewError("Incomplete effective structural index.")
            done = True
        elif done and re.fullmatch(r"\[validate-335\] PASS: [0-9]+ checks", line):
            passed = True
    if not (done and passed and hidden_done and hidden.issubset(names)):
        raise ReviewError("Complete successful 335 effective validation index required.")
    result = (names, hidden, hashlib.sha256(data).hexdigest())
    return (*result, structural) if structure else result

def verify_titles(records, drafts, path):
    from quest_manager_draft_file import bundle
    from quest_manager_editor import original
    names, hidden, digest = read_index(path)
    by_id = {r["id"]: r for r in records}
    entries = bundle(records, drafts)["drafts"]
    for entry in entries:
        qid = entry["id"]
        if qid in hidden or qid not in names or names[qid] != original(by_id[qid])["LogTitle"]:
            raise ReviewError(f"Quest {qid} is hidden, missing or its effective title differs. Candidate refused.")
    return digest
