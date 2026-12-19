"""Read the public effective 335 M0 structural index without executing Lua.
This is local, user-selected evidence, not authenticated provenance.
"""
import hashlib
import re
from pathlib import Path
from quest_manager_review import ReviewError, MAX_ID

MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 50000

def read_index(path, *, structure=False, include_absent=False):
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if not data or len(data) > MAX_BYTES:
            raise ReviewError("Invalid or oversized effective validation log.")
        lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeError):
        raise ReviewError("Unable to read effective validation log.") from None
    names, header, done, passed = {}, None, False, False
    labels = ("static_hidden_present", "static_hidden_absent")
    hidden_sets = {label: set() for label in labels}
    counts, ranges, seen_ranges, completed = {}, {}, {}, set()
    structural = {}
    for raw in lines:
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw).strip()
        line = re.sub(r"^[0-9T:.+-]+Z\s+", "", line)
        if any(line.startswith("NQ_STAGE3_INDEX "+label+" ") for label in labels):
            m = re.fullmatch(r"NQ_STAGE3_INDEX (static_hidden_present|static_hidden_absent) count=([0-9]{1,6}) ranges=([0-9]{1,6})", line)
            if not m or m[1] in counts:
                raise ReviewError("Invalid hidden quest index.")
            label, count, nranges = m[1], int(m[2]), int(m[3])
            if count > MAX_ROWS or not 0 <= nranges <= count or bool(count) != bool(nranges):
                raise ReviewError("Invalid hidden quest index size.")
            counts[label], ranges[label], seen_ranges[label] = count, nranges, 0
        elif any(line.startswith("NQ_STAGE3_RANGES "+label+" ") for label in labels):
            _, label, payload = line.split(" ", 2)
            if label not in counts or label in completed:
                raise ReviewError("Unexpected hidden quest range.")
            ids = hidden_sets[label]
            for token in payload.split(","):
                m = re.fullmatch(r"([0-9]{1,8})(?:-([0-9]{1,8}))?", token)
                if not m:
                    raise ReviewError("Invalid hidden quest range.")
                lo, hi = int(m[1]), int(m[2] or m[1])
                seen_ranges[label] += 1
                if not 1 <= lo <= hi <= MAX_ID or hi-lo+1 > MAX_ROWS or seen_ranges[label] > ranges[label]:
                    raise ReviewError("Invalid hidden quest range.")
                for qid in range(lo, hi+1):
                    if qid in ids or len(ids) >= counts[label]:
                        raise ReviewError("Duplicate or excessive hidden quest IDs.")
                    ids.add(qid)
        elif line in tuple("NQ_STAGE3_END "+label for label in labels):
            label = line.split(" ", 1)[1]
            if label not in counts or label in completed or len(hidden_sets[label]) != counts[label] or seen_ranges[label] != ranges[label]:
                raise ReviewError("Incomplete hidden quest index.")
            completed.add(label)
        elif line.startswith("NQ_STAGE3_STRUCT_INDEX "):
            m = re.fullmatch(r"NQ_STAGE3_STRUCT_INDEX count=([0-9]+) columns=22 version=1", line)
            if not m or header is not None or labels[0] not in completed:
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
    hidden, absent = (hidden_sets[label] for label in labels)
    if not (done and passed and labels[0] in completed and hidden.issubset(names)):
        raise ReviewError("Complete successful 335 effective validation index required.")
    if (labels[1] in counts and labels[1] not in completed) or absent.intersection(names):
        raise ReviewError("Incomplete or inconsistent absent blacklist evidence.")
    if include_absent and labels[1] not in completed:
        raise ReviewError("Complete present and absent blacklist evidence required for new quests.")
    result = (names, hidden | absent if include_absent else hidden, hashlib.sha256(data).hexdigest())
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
