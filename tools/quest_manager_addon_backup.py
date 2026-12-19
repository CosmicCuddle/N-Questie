"""Offline full addon folder snapshots. Never install or replace an addon.
Explicit offline SavedVariables selection supported; no world/master database access.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
from quest_manager_review import ReviewError

FORMAT = "naxx-addon-folder-backup-v1"
MANIFEST = "nq-addon-backup.json"
MAX_FILES = 10000
MAX_FILE = 32 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
REQUIRED = {"Questie-335.toc", "Questie.lua", "embeds.xml"}

def plain(path, directory=False):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, "st_file_attributes", 0) & 0x400 or
            not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
        raise ReviewError("Links, reparse points and special files are not supported.")
    return info

def relative_name(value):
    if not isinstance(value, str) or len(value) > 500:
        raise ReviewError("Invalid backup file path.")
    parts = value.split("/")
    for part in parts:
        if (not part or part in (".", "..") or part[-1] in (" ", ".")
                or any(ord(c) < 32 or c in chr(92)+chr(34)+":*?<>|" for c in part)
                or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", part.split(".")[0])
                or part.casefold() in (".git", MANIFEST.casefold())):
            raise ReviewError("Unsafe or unsupported backup file path.")
    return PurePosixPath(value)

def inventory(root):
    plain(root, True)
    files, folded, total = {}, set(), 0
    for base, dirs, names in os.walk(root, followlinks=False):
        directory = Path(base)
        for item in sorted(dirs + names):
            path = directory / item
            rel = path.relative_to(root).as_posix()
            relative_name(rel)
            if rel.casefold() in folded:
                raise ReviewError("Case-insensitive path collision.")
            folded.add(rel.casefold())
            if item in dirs:
                plain(path, True)
            else:
                info = plain(path)
                total += info.st_size
                if info.st_size > MAX_FILE or total > MAX_TOTAL or len(files) >= MAX_FILES:
                    raise ReviewError("Addon folder exceeds supported snapshot size.")
                files[rel] = info.st_size
    if not REQUIRED.issubset(files):
        raise ReviewError("Choose a complete Questie-335 addon folder.")
    return files

def destinations(source, destination):
    source, target = Path(source), Path(destination)
    plain(source, True)
    # Require an existing ordinary parent; refuse live AddOns/WTF destinations.
    plain(target.parent, True)
    s, t = source.resolve(), target.resolve()
    if s == t or s in t.parents or t in s.parents:
        raise ReviewError("Source and recovery destination must be separate folders.")
    if any(p.casefold() in ("addons", "wtf") for p in t.parts):
        raise ReviewError("Choose a destination outside AddOns and WTF.")
    if target.exists() or target.is_symlink():
        raise ReviewError("Choose a new destination folder, never an existing one.")
    return s, t

def copied(source, target, size, expected=None):
    before = plain(source)
    if before.st_size != size:
        raise ReviewError("Source file changed during review.")
    target.parent.mkdir(parents=True, exist_ok=True)
    digest, count = hashlib.sha256(), 0
    with source.open("rb") as inp, target.open("xb") as out:
        while True:
            block = inp.read(1024 * 1024)
            if not block:
                break
            count += len(block)
            if count > size:
                raise ReviewError("Source file grew during recovery.")
            digest.update(block)
            out.write(block)
        out.flush()
        os.fsync(out.fileno())
    after = plain(source)
    value = digest.hexdigest()
    if (count != size or before.st_mtime_ns != after.st_mtime_ns or
            before.st_size != after.st_size or (expected is not None and value != expected)):
        raise ReviewError("Source changed or backup integrity check failed.")
    return value

SV_FORMAT = "naxx-savedvariables-backup-v1"
SV_NAMES = {"questie-335.lua", "questie-335.lua.bak"}

def saved_inventory(root, recovery=False):
    plain(root, True)
    files, folded, total = {}, set(), 0
    for path in root.iterdir():
        key = path.name.casefold()
        if key not in SV_NAMES:
            if recovery:
                raise ReviewError("Unexpected file in SavedVariables backup.")
            continue
        relative_name(path.name)
        if key in folded:
            raise ReviewError("Duplicate SavedVariables filename.")
        folded.add(key)
        info = plain(path)
        total += info.st_size
        if info.st_size > MAX_FILE or total > MAX_TOTAL:
            raise ReviewError("SavedVariables file exceeds supported snapshot size.")
        files[path.name] = info.st_size
    if "questie-335.lua" not in folded:
        raise ReviewError("Choose an account or character SavedVariables folder containing Questie-335.lua.")
    return files

def create(source, destination, *, savedvariables=False):
    made = False
    try:
        source, target = destinations(source, destination)
        if savedvariables and source.name.casefold() != "savedvariables":
            raise ReviewError("Choose the actual SavedVariables directory or its offline copy.")
        scan = saved_inventory if savedvariables else inventory
        files = scan(source)
        target.mkdir()
        made = True
        payload = target / ("savedvariables" if savedvariables else "addon")
        payload.mkdir()
        entries = []
        for name, size in sorted(files.items()):
            digest = copied(source / name, payload / name, size)
            entries.append({"path": name, "size": size, "sha256": digest})
        if scan(source) != files:
            raise ReviewError("Source inventory changed during backup.")
        with (target / MANIFEST).open("x", encoding="utf-8") as out:
            json.dump({"format": SV_FORMAT if savedvariables else FORMAT, "files": entries}, out, sort_keys=True, indent=2)
            out.flush()
            os.fsync(out.fileno())
        return len(entries)
    except (OSError, ReviewError) as exc:
        if made:
            shutil.rmtree(target, ignore_errors=True)
        if isinstance(exc, ReviewError):
            raise
        raise ReviewError("Unable to create offline addon backup.") from None

def restore(source, destination, *, savedvariables=False):
    made = False
    try:
        source, target = destinations(source, destination)
        manifest = source / MANIFEST
        info = plain(manifest)
        if info.st_size > 8 * 1024 * 1024:
            raise ReviewError("Oversized addon backup manifest.")
        from quest_manager_draft_file import _unique
        with manifest.open(encoding="utf-8") as stream:
            doc = json.load(stream, object_pairs_hook=_unique)
        if (not isinstance(doc, dict) or set(doc) != {"format", "files"} or
                doc["format"] != (SV_FORMAT if savedvariables else FORMAT) or not isinstance(doc["files"], list) or
                not 1 <= len(doc["files"]) <= MAX_FILES):
            raise ReviewError("Unsupported addon backup manifest.")
        payload = source / ("savedvariables" if savedvariables else "addon")
        files = saved_inventory(payload, recovery=True) if savedvariables else inventory(payload)
        entries = {}
        for row in doc["files"]:
            if not isinstance(row, dict) or set(row) != {"path", "size", "sha256"}:
                raise ReviewError("Invalid addon manifest entry.")
            name = str(relative_name(row["path"]))
            size, digest = row["size"], row["sha256"]
            if (name in entries or type(size) is not int or files.get(name) != size or
                    not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                raise ReviewError("Manifest does not match backup contents.")
            entries[name] = (size, digest)
        if set(entries) != set(files):
            raise ReviewError("Backup contains missing or unexpected files.")
        target.mkdir()
        made = True
        for name, (size, digest) in sorted(entries.items()):
            copied(payload / name, target / name, size, digest)
        return len(entries)
    except (OSError, ValueError, UnicodeError, RecursionError, ReviewError) as exc:
        if made:
            shutil.rmtree(target, ignore_errors=True)
        if isinstance(exc, ReviewError):
            raise
        raise ReviewError("Unable to restore offline addon backup.") from None
