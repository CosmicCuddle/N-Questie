"""Build and verify a manifest-pinned, Git-free compiler baseline.

The expected manifest SHA256 MUST come from the trusted application/build,
not from the selected folder. No automatic trust of adjacent manifests.
Only build-time creation uses Git; runtime verification is read-only.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

from quest_manager_addon_backup import plain,relative_name,MAX_FILES,MAX_TOTAL,MAX_FILE
from quest_manager_package import ROOTS,REQUIRED,json_bytes
from quest_manager_draft_file import _unique
from quest_manager_review import ReviewError
from quest_manager_test_bundle import runtime_name,DATA,CORRECTION

MANIFEST="nq-baseline-manifest.json"
FORMAT="nq-portable-baseline-v1"
MAX_MANIFEST=4*1024*1024
VALIDATOR="cli/validate-335.lua"

def valid_hash(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None

def root_path(path):
    root=Path(path)
    if not root.is_absolute() or any(p.casefold() in ("addons","wtf") for p in root.resolve().parts):
        raise ReviewError("Choose a separate offline compiler baseline.")
    for parent in (root,*root.parents):
        plain(parent,True)
    return root

def identity(doc):
    if not isinstance(doc,dict) or set(doc)!={"format","revision","runtime","files"} or doc["format"]!=FORMAT:
        raise ReviewError("Invalid portable baseline manifest.")
    if not isinstance(doc["revision"],str) or not re.fullmatch(r"[0-9a-f]{40}",doc["revision"]):
        raise ReviewError("Invalid portable baseline revision.")
    runtime=doc["runtime"];files=doc["files"]
    if (not isinstance(runtime,list) or any(not isinstance(n,str) for n in runtime)
            or runtime!=sorted(set(runtime)) or not isinstance(files,dict) or len(files)>MAX_FILES
            or not set(runtime).issubset(files) or not (REQUIRED|{DATA,CORRECTION}).issubset(runtime)
            or not ROOTS.issubset({n.split("/")[0] for n in runtime}) or VALIDATOR not in files):
        raise ReviewError("Incomplete portable baseline inventory.")
    folded=set()
    for name,digest in files.items():
        relative_name(name)
        if name.casefold() in folded or not valid_hash(digest):
            raise ReviewError("Invalid portable baseline member.")
        folded.add(name.casefold())
        if name in runtime:runtime_name(name)
        elif not (name.endswith(".lua") and name.startswith(("cli/","tools/validation/"))):
            raise ReviewError("Unexpected portable validator member.")
    return {"revision":doc["revision"],"runtime":runtime,"files":files}

def verify(root,expected_sha):
    """Return the same trusted identity as a clean Git snapshot, without Git."""
    from quest_manager_stage import sha_file
    try:
        if not valid_hash(expected_sha):raise ReviewError("Trusted baseline manifest pin required.")
        root=root_path(root);manifest=root/MANIFEST
        if plain(manifest).st_size>MAX_MANIFEST:raise ReviewError("Oversized baseline manifest.")
        with manifest.open("rb") as stream:raw=stream.read(MAX_MANIFEST+1)
        if len(raw)>MAX_MANIFEST or hashlib.sha256(raw).hexdigest()!=expected_sha:
            raise ReviewError("Portable baseline manifest differs from the trusted build.")
        snapshot=identity(json.loads(raw.decode("ascii"),object_pairs_hook=_unique))
        actual=set();total=0
        for base,dirs,names in os.walk(root,followlinks=False):
            directory=Path(base)
            for name in dirs:plain(directory/name,True)
            for name in names:
                path=directory/name;rel=path.relative_to(root).as_posix()
                if rel==MANIFEST:continue
                if rel not in snapshot["files"] or len(actual)>=MAX_FILES:
                    raise ReviewError("Unexpected file in portable baseline.")
                total+=plain(path).st_size
                if total>MAX_TOTAL or sha_file(path)!=snapshot["files"][rel]:
                    raise ReviewError("Portable baseline file differs from the trusted build.")
                actual.add(rel)
        if actual!=set(snapshot["files"]):raise ReviewError("Portable baseline is incomplete.")
        return snapshot
    except ReviewError:raise
    except (OSError,ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        raise ReviewError("Unable to verify portable baseline.") from None

def create(repo,destination,git_exe=None):
    """CI-only: snapshot a clean trusted checkout and publish a new directory."""
    from quest_manager_correction_stage import snapshot
    from quest_manager_stage import executable,sha_file
    repo=Path(repo).resolve();target=Path(destination).absolute()
    root_path(target.parent)
    if target.exists() or target.is_symlink() or target==repo or repo in target.parents or target in repo.parents:
        raise ReviewError("Choose a new separate offline baseline directory.")
    git_exe=executable("git",git_exe)
    selected=snapshot(repo,git_exe)
    raw=json_bytes({"format":FORMAT,**selected})
    if len(raw)>MAX_MANIFEST:raise ReviewError("Oversized baseline manifest.")
    identity(json.loads(raw))
    pin=hashlib.sha256(raw).hexdigest();made=False
    try:
        target.mkdir();made=True
        for name,digest in selected["files"].items():
            source=repo/name;out=target/name
            for parent in source.parents:
                if parent==repo:break
                plain(parent,True)
            out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,out)
            if sha_file(out)!=digest:raise ReviewError("Baseline changed during copying.")
        if snapshot(repo,git_exe)!=selected:raise ReviewError("Checkout changed during baseline assembly.")
        (target/MANIFEST).write_bytes(raw)
        if verify(target,pin)!=selected:raise ReviewError("Baseline verification differs from source.")
        return pin
    except BaseException:
        if made:shutil.rmtree(target,ignore_errors=True)
        raise

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("checkout");parser.add_argument("destination")
    args=parser.parse_args()
    print(create(args.checkout,args.destination))
