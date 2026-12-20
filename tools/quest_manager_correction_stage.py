"""Compile exact saved title proposals in a disposable trusted checkout.
No saved Lua execution, no exclusion activation or installation approval.
"""
import re
import shutil
import tempfile
from pathlib import Path
from quest_manager_correction_review import verify_saved
from quest_manager_master import select, load
from quest_manager_generate import generate, guarded_pairs, lua_title
from quest_manager_package import ROOTS, REQUIRED, hash_bytes, json_bytes
from quest_manager_addon_backup import relative_name, plain, MAX_TOTAL, MAX_FILES
from quest_manager_stage import projection, run_compile, executable, replace_once, git, sha_file, preflight, VALIDATOR, trusted_snapshot
from quest_manager_backup import publish
from quest_manager_review import ReviewError

CORRECTION=Path("Compat/NQuestieExistingQuestCorrections.lua")
SUFFIX=".nqcorrectioncompile.json"

def snapshot(repo,git_exe):
    """Exact trusted source snapshot including the harness; never an archive."""
    repo=Path(repo).resolve()
    if any(p.casefold() in ("addons","wtf") for p in repo.parts): raise ReviewError("Choose a separate trusted development checkout.")
    paths=sorted(ROOTS|REQUIRED|{"cli","tools/validation"})
    if git(repo,"status","--porcelain","--untracked-files=all","--",*paths,git_exe=git_exe).strip():
        raise ReviewError("Trusted runtime and validator checkout must be clean.")
    revision=git(repo,"rev-parse","HEAD",git_exe=git_exe).decode("ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}",revision): raise ReviewError("Invalid checkout revision.")
    tracked=git(repo,"ls-files","-z","--",*paths,git_exe=git_exe).decode("utf-8").split(chr(0))
    runtime={p for p in tracked if p and (p in REQUIRED or p.split("/")[0] in ROOTS)}
    validators={p for p in tracked if p and (p.startswith("cli/") or p.startswith("tools/validation/")) and p.endswith(".lua")}
    if len(runtime|validators)>MAX_FILES or not REQUIRED.issubset(runtime) or CORRECTION.as_posix() not in runtime or VALIDATOR.as_posix() not in validators:
        raise ReviewError("Incomplete or oversized trusted checkout.")
    files={};total=0
    for name in sorted(runtime|validators):
        relative_name(name);path=repo/name
        total+=plain(path).st_size
        if total>MAX_TOTAL: raise ReviewError("Trusted checkout exceeds size limit.")
        files[name]=sha_file(path)
    return {"revision":revision,"runtime":sorted(runtime),"files":files}

def inspect(proposal,master,evidence,repo,git_exe=None,baseline_sha=None):
    review,digest=verify_saved(proposal,master,evidence)
    if review["mode"] not in ("title","source-title"): raise ReviewError("Exclusion activation needs separately approved behaviour.")
    checkout=trusted_snapshot(Path(repo).resolve(),git_exe,baseline_sha)
    return {"format":"naxx-correction-staging-binding-v1","scope":"isolated-title-compiler-only",
            "proposal":review,"proposalSha256":digest,"checkout":checkout,
            "installationApproved":False,"generationApproved":False}

def compile_titles(proposal,master,evidence,*,repo,confirmed_binding,git_exe=None,lua_exe=None,bundle_target=None,baseline_sha=None):
    import quest_manager_test_bundle as test_bundle
    if bundle_target is not None: bundle_target=test_bundle.target_path(bundle_target)
    if baseline_sha is None:git_exe=executable("git",git_exe)
    lua_exe=executable("lua",lua_exe);repo=Path(repo).resolve()
    binding=inspect(proposal,master,evidence,repo,git_exe,baseline_sha=baseline_sha)
    if binding!=confirmed_binding: raise ReviewError("Proposal, evidence or checkout changed; review again.")
    review=binding["proposal"];checkout=binding["checkout"]
    ids=[r["id"] for r in review["records"]]
    rows,drafts,_=select(master,ids)
    if verify_saved(proposal,master,evidence)!=(review,binding["proposalSha256"]): raise ReviewError("Reviewed inputs changed.")
    if review["mode"]=="source-title":
        candidate=guarded_pairs([f"    [{r['id']}] = {{{lua_title(r['operation']['expected'])}, {lua_title(r['operation']['replacement'])}}}," for r in review["records"]])
    else:
        candidate=generate(rows,drafts)
    expected_names={r["id"]:r["operation"]["replacement"] for r in review["records"]}
    original=projection(evidence)
    if original[-1]!=review["evidenceSha256"]: raise ReviewError("Compiled evidence changed.")
    with tempfile.TemporaryDirectory(prefix="nq-title-stage-") as directory:
        root=Path(directory)
        for name,digest in checkout["files"].items():
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/name,target)
            if sha_file(target)!=digest: raise ReviewError("Trusted checkout changed during copy.")
        # Check only runtime paths; the copied harness is intentionally separate.
        # Package inventory needs a runtime-only root, so check this via the tracked list.
        actual={p.relative_to(root).as_posix() for base in ROOTS for p in (root/base).rglob("*") if p.is_file()}|REQUIRED
        if actual!=set(checkout["runtime"]): raise ReviewError("Runtime copy inventory mismatch.")
        preflight(lua_exe,root)
        baseline=run_compile(root,root/"baseline.log",lua_exe)
        if baseline[:4]!=original[:4]: raise ReviewError("Fresh baseline differs from reviewed evidence.")
        old=(root/CORRECTION).read_bytes();validator=(root/VALIDATOR).read_text(encoding="utf-8")
        marker="local failures, passes = {}, 0"
        rules=chr(10).join(f"assert(ALLOWED.questData[{q}]==nil, 'protected correction overlap'); ALLOWED.questData[{q}]={{[QK.name]=true}}" for q in ids)
        script=replace_once(validator,marker,rules+chr(10)+marker)
        addition=chr(10).join(["","-- ISOLATED title staging only; do not install.","do","local candidate=(function()",candidate,"end)()",
            "QuestieCompat.RegisterCorrection('questData',function()",
            "local db=QuestieLoader:ImportModule('QuestieDB')",
            "local result,reason=candidate(db.questData,db.questKeys)","assert(result,reason)","return result","end)","end",""])
        staged_bytes=old+addition.encode("ascii")
        (root/CORRECTION).write_bytes(staged_bytes);(root/VALIDATOR).write_text(script,encoding="utf-8")
        staged=run_compile(root,root/"staged.log",lua_exe)
        expected=dict(baseline[0]);expected.update(expected_names)
        if staged[0]!=expected or staged[1:4]!=baseline[1:4]: raise ReviewError("Unexpected compiled quest change.")
        for name in checkout["runtime"]:
            wanted=hash_bytes(staged_bytes) if name==CORRECTION.as_posix() else checkout["files"][name]
            if sha_file(root/name)!=wanted: raise ReviewError("Unexpected staged runtime file change.")
        if inspect(proposal,master,evidence,repo,git_exe,baseline_sha=baseline_sha)!=binding: raise ReviewError("Reviewed inputs or trusted checkout changed during compilation.")
        result={"format":"naxx-quest-title-compile-v1","binding":binding,"compilerValidation":"passed-isolated",
                "changedIds":ids,"existingRecords":len(expected),"protectedHiddenIds":len(staged[1]),
                "baselineCompiledSha256":baseline[-1],"stagedCompiledSha256":staged[-1],
                "stagedCorrectionSha256":hash_bytes(staged_bytes),"nativeValidation":"pending",
                "generationApproved":False,"installationApproved":False}
        if bundle_target is not None:
            runtime={name:{"sha256":checkout["files"][name]} for name in checkout["runtime"]}
            result["baselineRuntimeSha256"]=hash_bytes(json_bytes({name:entry["sha256"] for name,entry in runtime.items()}))
            test_bundle.build(bundle_target,root,repo,runtime,result)
        return result

def save_report(target,proposal,master,evidence,*,repo,confirmed_binding,git_exe=None,lua_exe=None):
    target=Path(target)
    if target.exists() or not target.name.lower().endswith(SUFFIX) or any(p.casefold() in ("addons","wtf") for p in target.resolve().parts):
        raise ReviewError("Choose a new private correction compile report.")
    report=compile_titles(proposal,master,evidence,repo=repo,confirmed_binding=confirmed_binding,git_exe=git_exe,lua_exe=lua_exe)
    publish(target,json_bytes(report));return report
