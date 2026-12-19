"""Local byte-for-byte recovery copies of manager draft/candidate files.
No executable loading, archive extraction, stored paths, or replacement.
Hashes detect accidental corruption, not maliciously modified backups.
"""
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import tempfile
from quest_manager_review import ReviewError, MAX_BATCH, MAX_ID, EXCLUDED
from quest_manager_editor import FIELDS, TEXT_FIELDS
from quest_manager_draft_file import FORMAT, SUFFIX as DRAFT_SUFFIX, MAX_BYTES, _unique
from quest_manager_generate import SUFFIX as CANDIDATE_SUFFIX

SUFFIX = ".nqbackup.json"
BACKUP_FORMAT = "naxx-quest-file-backup-v1"
KINDS = {"draft": DRAFT_SUFFIX, "candidate": CANDIDATE_SUFFIX}
MAX_BACKUP = 24 * 1024 * 1024

def read_bytes(path, limit):
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError:
        raise ReviewError("Unable to read selected local file.") from None
    if not data or len(data) > limit:
        raise ReviewError("Empty or oversized local file.")
    return data

def decode_json(data):
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, UnicodeError, RecursionError):
        raise ReviewError("Invalid local backup or draft format.") from None

def validate_payload(kind, data):
    if kind == "draft":
        doc = decode_json(data)
        if (not isinstance(doc, dict) or set(doc) != {"format", "drafts"}
                or doc["format"] != FORMAT or not isinstance(doc["drafts"], list)
                or not 1 <= len(doc["drafts"]) <= MAX_BATCH):
            raise ReviewError("Unsupported draft backup payload.")
        seen = set()
        for row in doc["drafts"]:
            if (not isinstance(row, dict) or set(row) != {"id", "sourceSha256", "fields"}
                    or type(row["id"]) is not int or not 1 <= row["id"] <= MAX_ID
                    or row["id"] in EXCLUDED or row["id"] in seen
                    or not isinstance(row["sourceSha256"], str)
                    or len(row["sourceSha256"]) != 64
                    or any(c not in "0123456789abcdef" for c in row["sourceSha256"])
                    or not isinstance(row["fields"], dict) or set(row["fields"]) != set(FIELDS)
                    or any(not isinstance(row["fields"][f], str) for f in TEXT_FIELDS)
                    or any(type(row["fields"][f]) is not int for f in FIELDS if f not in TEXT_FIELDS)):
                raise ReviewError("Unsupported draft backup entry.")
            seen.add(row["id"])
    elif kind == "candidate":
        # A backup is opaque recovery data, not Lua approval or verification.
        try:
            text = data.decode("ascii")
        except UnicodeError:
            raise ReviewError("Unsupported candidate backup payload.") from None
        lines = text.splitlines()
        if lines and lines[0].startswith("-- User-selected M0 evidence SHA256: "):
            lines = lines[1:]
        if not lines or lines[0] != "-- N-Questie review-only title correction candidate. NOT an active addon.":
            raise ReviewError("Only manager review candidates can be backed up.")
    else:
        raise ReviewError("Unsupported backup file kind.")

def publish(target, data):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".nqbackup-",
                                         suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, target)
    except FileExistsError:
        raise ReviewError("Destination already exists; choose a new filename.") from None
    except OSError:
        raise ReviewError("Unable to write a new recovery file on this filesystem.") from None
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

def backup(source, destination):
    source, target = Path(source), Path(destination)
    kind = next((k for k, suffix in KINDS.items() if source.name.lower().endswith(suffix)), None)
    if kind is None or not target.name.lower().endswith(SUFFIX):
        raise ReviewError("Select a manager draft or candidate and a .nqbackup.json destination.")
    data = read_bytes(source, MAX_BYTES)
    validate_payload(kind, data)
    document = {"format": BACKUP_FORMAT, "kind": kind, "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "payload": base64.b64encode(data).decode("ascii")}
    encoded = json.dumps(document, separators=(",", ":"), sort_keys=True).encode("ascii")
    if len(encoded) > MAX_BACKUP:
        raise ReviewError("Backup exceeds supported size.")
    publish(target, encoded)
    return kind

def inspect(path):
    if not Path(path).name.lower().endswith(SUFFIX):
        raise ReviewError("Choose a .nqbackup.json file.")
    doc = decode_json(read_bytes(path, MAX_BACKUP))
    if (not isinstance(doc, dict) or set(doc) != {"format", "kind", "size", "sha256", "payload"}
            or doc["format"] != BACKUP_FORMAT or not isinstance(doc["kind"], str)
            or doc["kind"] not in KINDS or type(doc["size"]) is not int
            or not 1 <= doc["size"] <= MAX_BYTES or not isinstance(doc["payload"], str)
            or not isinstance(doc["sha256"], str)):
        raise ReviewError("Unsupported backup format.")
    try:
        data = base64.b64decode(doc["payload"], validate=True)
    except (ValueError, binascii.Error):
        raise ReviewError("Corrupt backup payload.") from None
    if len(data) != doc["size"] or hashlib.sha256(data).hexdigest() != doc["sha256"]:
        raise ReviewError("Backup integrity check failed. Nothing restored.")
    validate_payload(doc["kind"], data)
    return doc["kind"], data

def restore(source, destination):
    kind, data = inspect(source)
    target = Path(destination)
    if not target.name.lower().endswith(KINDS[kind]):
        raise ReviewError("Destination must match the backed-up file type.")
    publish(target, data)
    return kind
