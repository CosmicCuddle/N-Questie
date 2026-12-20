"""Bundled compiler resources; no implicit trust in external directories.

Only PyInstaller's own extracted application data is eligible. Pins are
embedded at build time in that executable, not read beside a user checkout.
This provides integrity, not a signature or protection from same-user tampering.
"""
import json
from pathlib import Path
import sys
from quest_manager_baseline import create,verify,valid_hash
from quest_manager_toolchain import digest
from quest_manager_addon_backup import plain
from quest_manager_review import ReviewError

FORMAT="nq-bundled-compiler-v1"
DIRECTORY="nq-portable"
PINS="pins.json"

def verify_resources(root):
    root=Path(root)
    try:
        plain(root,True)
        path=root/PINS
        if plain(path).st_size>4096:raise ReviewError("Invalid bundled compiler pins.")
        with path.open("rb") as stream:raw=stream.read(4097)
        pins=json.loads(raw.decode("ascii"))
        if not isinstance(pins,dict) or set(pins)!={"format","baselineSha256","compilerSha256"} or pins["format"]!=FORMAT or not all(valid_hash(pins[k]) for k in ("baselineSha256","compilerSha256")):
            raise ReviewError("Invalid bundled compiler pins.")
        compiler=root/"compiler";plain(compiler,True)
        lua=compiler/"lua.exe"
        if digest(lua)!=pins["compilerSha256"]:raise ReviewError("Bundled compiler integrity check failed.")
        baseline=root/"baseline"
        verify(baseline,pins["baselineSha256"])
        return {"checkout":str(baseline),"lua":str(lua),"baselineSha256":pins["baselineSha256"],"compilerSha256":pins["compilerSha256"]}
    except ReviewError:raise
    except (OSError,ValueError,TypeError,UnicodeError):
        raise ReviewError("Bundled compiler resources are missing or invalid. Re-extract the trusted development package.") from None

def locate():
    if not getattr(sys,"frozen",False):return None
    root=Path(sys._MEIPASS)/DIRECTORY
    if not root.exists() and not root.is_symlink():return None
    return verify_resources(root)

def recheck(expected):
    if locate()!=expected:
        raise ReviewError("Bundled compiler changed since review. No update generated.")

def assemble(checkout,portable,destination):
    """CI only: exact pinned baseline + already built compiler + license data."""
    import shutil
    root=Path(destination).absolute();portable=Path(portable).resolve()
    if root.exists():raise ReviewError("Choose a new bundle resource directory.")
    root.mkdir()
    try:
        build=json.loads((portable/"compiler-build.json").read_text(encoding="ascii"))
        if build.get("architecture")!="windows-x64" or build.get("staticBit32") is not True or digest(portable/"lua.exe")!=build.get("compilerSha256"):
            raise ReviewError("Portable compiler differs from its build record.")
        target=root/"compiler";target.mkdir()
        for name in ("lua.exe","LUA-COPYRIGHT.txt","BIT32-LICENSE.txt","compiler-build.json"):
            plain(portable/name);shutil.copy2(portable/name,target/name)
        baseline_pin=create(checkout,root/"baseline")
        pins={"format":FORMAT,"baselineSha256":baseline_pin,"compilerSha256":build["compilerSha256"]}
        (root/PINS).write_text(json.dumps(pins,sort_keys=True),encoding="ascii")
        verify_resources(root)
        return pins
    except BaseException:
        shutil.rmtree(root,ignore_errors=True);raise

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("checkout");parser.add_argument("portable");parser.add_argument("destination")
    args=parser.parse_args()
    print(json.dumps(assemble(args.checkout,args.portable,args.destination),sort_keys=True))
