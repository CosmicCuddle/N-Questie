"""Review-only, unregistered title correction candidates for Questie 3.3.5a."""
import os
from pathlib import Path
import tempfile
from quest_manager_draft_file import bundle
from quest_manager_editor import draft, original
from quest_manager_review import ReviewError

SUFFIX = ".nqcandidate.lua"
RESERVED = frozenset((2001, 9685, 109681, 109684))

def lua_title(value):
    if not isinstance(value, str) or not value.strip() or value == "nil":
        raise ReviewError("Invalid Questie name.")
    try:
        data = value.encode("utf-8")
    except UnicodeError:
        raise ReviewError("Invalid Questie name encoding.") from None
    if len(data) > 255 or any(b < 32 or b == 127 for b in data):
        raise ReviewError("Questie names must fit 255 UTF-8 bytes without control characters.")
    return chr(34) + "".join(chr(b) if 32 <= b <= 126 and b not in (34, 92)
                            else chr(92) + format(b, "03d") for b in data) + chr(34)

def generate(records, drafts):
    data = bundle(records, drafts)
    by_id = {r["id"]: r for r in records}
    rows = []
    for entry in data["drafts"]:
        qid = entry["id"]
        if qid in RESERVED:
            raise ReviewError(f"Quest {qid} needs its dedicated reviewed correction path.")
        record = by_id[qid]
        candidate = draft(record, entry["fields"])
        if candidate is None or set(candidate["changes"]) != {"LogTitle"}:
            raise ReviewError("Generation currently supports title-only drafts. Other changes require review.")
        expected = lua_title(original(record)["LogTitle"])
        replacement = lua_title(candidate["fields"]["LogTitle"])
        rows.append(f"    [{qid}] = {{{expected}, {replacement}}},")
    return guarded_pairs(rows)

def guarded_pairs(rows):
    """Internal Lua emitter; rows must already be bound to exact reviewed inputs."""
    lines = [
        "-- N-Questie review-only title correction candidate. NOT an active addon.",
        "-- Expected name is from reviewed world data; verify actual Questie data.",
        "-- Do not register or add to a TOC without separate review and approval.",
        "local names = {", *rows, "}",
        "return function(database, keys)",
        "    if type(database) ~= 'table' or type(keys) ~= 'table' or keys.name ~= 1 then return nil, 'schema' end",
        "    local updates = {}",
        "    for id, pair in pairs(names) do",
        "        local record = database[id]",
        "        if type(record) ~= 'table' or record[keys.name] ~= pair[1] then",
        "            return nil, 'name mismatch or missing quest'",
        "        end",
        "        updates[id] = {[keys.name] = pair[2]}",
        "    end",
        "    return updates",
        "end", ""
    ]
    return chr(10).join(lines)

def save(path, records, drafts, evidence_path=None):
    target = Path(path)
    if not target.name.lower().endswith(SUFFIX):
        raise ReviewError("Choose a .nqcandidate.lua file.")
    content = generate(records, drafts)
    if evidence_path is not None:
        from quest_manager_effective_titles import verify_titles
        digest = verify_titles(records, drafts, evidence_path)
        content = "-- User-selected M0 evidence SHA256: " + digest + chr(10) + content
    payload = content.encode("ascii")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".nqcandidate-",
                                         suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, target)
    except FileExistsError:
        raise ReviewError("Candidate already exists. Choose a new filename.") from None
    except OSError:
        raise ReviewError("Unable to save a new candidate on this filesystem.") from None
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
