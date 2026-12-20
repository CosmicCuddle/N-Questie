"""Remember an explicitly trusted local compiler setup, without installing tools.

The Windows current-user profile pins executable bytes and checkout revision.
It does not authenticate tool vendors or their supporting DLLs/modules.
The full compiler still validates the clean checkout and Lua 5.1/bit32.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import quest_manager_profiles as profiles
import quest_manager_stage as stage
from quest_manager_addon_backup import plain
from quest_manager_review import ReviewError

MAGIC=b"NQCOMPILER1\n"
MAX_EXE=128*1024*1024
FIELDS={"checkout","git","lua","revision","gitSha256","luaSha256"}

def profile_path():
    return profiles.profile_path().with_name("compiler.dpapi")

def digest(path):
    try:
        path=Path(path);before=plain(path)
        if not 0<before.st_size<=MAX_EXE:
            raise ReviewError("Compiler executable exceeds the supported size.")
        value=hashlib.sha256();count=0
        with path.open("rb") as stream:
            for block in iter(lambda:stream.read(1024*1024),b""):
                count+=len(block)
                if count>before.st_size:raise ReviewError("Compiler executable changed.")
                value.update(block)
        after=plain(path)
        if count!=before.st_size or after.st_size!=count or after.st_mtime_ns!=before.st_mtime_ns:
            raise ReviewError("Compiler executable changed.")
        return value.hexdigest()
    except OSError:
        raise ReviewError("Saved compiler executable is unavailable.") from None

def paths(checkout,git_path,lua_path):
    try:
        repo=Path(checkout)
        if not repo.is_absolute() or any(p.casefold() in ("addons","wtf") for p in repo.resolve().parts):
            raise ReviewError("Choose a separate trusted development checkout.")
        plain(repo,True)
        git_path=stage.executable("git",git_path)
        lua_path=stage.executable("lua",lua_path)
        return str(repo.resolve()),git_path,lua_path
    except OSError:
        raise ReviewError("Trusted checkout is unavailable.") from None

def capture(checkout,git_path,lua_path):
    checkout,git_path,lua_path=paths(checkout,git_path,lua_path)
    git_hash=digest(git_path);lua_hash=digest(lua_path)
    revision=stage.git(Path(checkout),"rev-parse","HEAD",git_exe=git_path).decode("ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}",revision):raise ReviewError("Invalid trusted checkout revision.")
    if digest(git_path)!=git_hash or digest(lua_path)!=lua_hash:
        raise ReviewError("Compiler executables changed during verification.")
    return {"checkout":checkout,"git":git_path,"lua":lua_path,"revision":revision,
            "gitSha256":git_hash,"luaSha256":lua_hash}

def validate(value,check_revision=False):
    if not isinstance(value,dict) or set(value)!=FIELDS or any(type(v) is not str for v in value.values()):
        raise ReviewError("Invalid saved compiler setup.")
    if not re.fullmatch(r"[0-9a-f]{40}",value["revision"]) or any(not re.fullmatch(r"[0-9a-f]{64}",value[k]) for k in ("gitSha256","luaSha256")):
        raise ReviewError("Invalid saved compiler identity.")
    actual=paths(value["checkout"],value["git"],value["lua"])
    if actual!=(value["checkout"],value["git"],value["lua"]) or digest(actual[1])!=value["gitSha256"] or digest(actual[2])!=value["luaSha256"]:
        raise ReviewError("Compiler files changed. Choose and confirm the trusted setup again.")
    if check_revision and capture(*actual)!=value:
        raise ReviewError("Checkout revision changed. Choose and confirm the trusted setup again.")
    return actual

def save(value,path=None):
    validate(value,check_revision=True)
    target=profile_path() if path is None else Path(path)
    data=MAGIC+profiles._dpapi(json.dumps(value,sort_keys=True,separators=(",",":")).encode("utf-8"))
    if len(data)>profiles.MAX_BLOB:raise ReviewError("Compiler setup is too large.")
    tmp=None
    try:
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix=".compiler-",suffix=".tmp",delete=False) as stream:
            tmp=Path(stream.name);stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,target)
    except OSError:
        raise ReviewError("Unable to save compiler setup locally.") from None
    finally:
        if tmp is not None:
            try:tmp.unlink(missing_ok=True)
            except OSError:pass

def load(path=None):
    target=profile_path() if path is None else Path(path)
    try:
        with target.open("rb") as stream:data=stream.read(profiles.MAX_BLOB+1)
    except FileNotFoundError:return None
    except OSError:raise ReviewError("Unable to read saved compiler setup.") from None
    if len(data)>profiles.MAX_BLOB or not data.startswith(MAGIC):
        raise ReviewError("Invalid saved compiler setup.")
    try:value=json.loads(profiles._dpapi(data[len(MAGIC):],decrypt=True))
    except (ValueError,TypeError,UnicodeError):raise ReviewError("Invalid protected compiler setup.") from None
    validate(value)
    return value

def forget(path=None):
    try:(profile_path() if path is None else Path(path)).unlink(missing_ok=True)
    except OSError:raise ReviewError("Unable to remove saved compiler setup.") from None
