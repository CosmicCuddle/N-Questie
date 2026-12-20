"""CI only: exercise a synthetic title correction in the real 335 compiler."""
import shutil
import sys
import tempfile
from pathlib import Path
from quest_manager_stage import projection, run_compile, executable, replace_once
from quest_manager_package import ROOTS, REQUIRED
from quest_manager_effective_integration import reviewed
from quest_manager_generate import generate
from quest_manager_editor import Drafts, original

def main(log):
    base=projection(log);qid=6;title=base[0][qid];replacement="Synthetic title correction fixture"
    assert qid not in base[1] and title=="Bounty on Garrick Padfoot"
    row=reviewed(qid,title);drafts=Drafts();drafts.put(row,dict(original(row),LogTitle=replacement))
    candidate=generate([row],drafts)
    repo=Path.cwd();correction=Path("Compat/NQuestieExistingQuestCorrections.lua");validator=Path("cli/validate-335.lua")
    original_correction=(repo/correction).read_bytes();original_validator=(repo/validator).read_bytes()
    with tempfile.TemporaryDirectory(prefix="nq-title-compile-") as directory:
        root=Path(directory)
        for name in REQUIRED: shutil.copy2(repo/name,root/name)
        for name in ROOTS|{"cli"}: shutil.copytree(repo/name,root/name)
        shutil.copytree(repo/"tools/validation",root/"tools/validation")
        addition=chr(10).join(["","-- Synthetic CI fixture only.","do","local candidate=(function()",candidate,"end)()",
            "QuestieCompat.RegisterCorrection('questData',function()",
            "local db=QuestieLoader:ImportModule('QuestieDB')",
            "local result,reason=candidate(db.questData,db.questKeys)","assert(result,reason)","return result","end)","end",""])
        (root/correction).write_bytes(original_correction+addition.encode("ascii"))
        marker="local failures, passes = {}, 0"
        rule="assert(ALLOWED.questData[6]==nil, 'protected correction overlap'); ALLOWED.questData[6]={[QK.name]=true}"
        (root/validator).write_text(replace_once(original_validator.decode("utf-8"),marker,rule+chr(10)+marker),encoding="utf-8")
        staged=run_compile(root,root/"compiled.log",executable("lua"))
        expected=dict(base[0]);expected[qid]=replacement
        assert staged[0]==expected and staged[1:4]==base[1:4]
        assert (repo/correction).read_bytes()==original_correction and (repo/validator).read_bytes()==original_validator
        print("NQ_MANAGER_FULL_TITLE_CORRECTION_PASS changed=1 existingRecords="+str(len(expected)))

if __name__=="__main__": main(sys.argv[1])
