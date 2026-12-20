"""CI only: actual saved proposal -> isolated full title compiler."""
import sys
import tempfile
from pathlib import Path
from quest_manager_stage import projection
from quest_manager_effective_integration import reviewed
from quest_manager_editor import Drafts, original, ReviewError
from quest_manager_master import save as save_master
from quest_manager_correction_review import prepare, save
from quest_manager_correction_stage import inspect, save_report

def main(log):
    base=projection(log);qid=6;title=base[0][qid];replacement="Synthetic title correction fixture"
    assert qid not in base[1] and title=="Bounty on Garrick Padfoot"
    row=reviewed(qid,title);drafts=Drafts();drafts.put(row,dict(original(row),LogTitle=replacement))
    with tempfile.TemporaryDirectory(prefix="nq-title-proposal-") as directory:
        root=Path(directory);master=root/"master.nqmaster.json";proposal=root/"title.nqcorrection.json";target=root/"title.nqcorrectioncompile.json"
        save_master(master,[row],drafts)
        reason="Synthetic CI only"
        review=prepare(master,log,[qid],reason=reason)
        save(proposal,master,log,[qid],mode="title",reason=reason,expected=review)
        binding=inspect(proposal,master,log,Path.cwd())
        try:
            save_report(target,proposal,master,log,repo=Path.cwd(),confirmed_binding={})
        except ReviewError: pass
        else: raise AssertionError("Unconfirmed staging accepted")
        assert not target.exists()
        result=save_report(target,proposal,master,log,repo=Path.cwd(),confirmed_binding=binding)
        assert result["changedIds"]==[qid] and result["existingRecords"]==9164 and result["protectedHiddenIds"]==1433
        assert not result["generationApproved"] and not result["installationApproved"] and target.is_file()
        print("NQ_MANAGER_FULL_TITLE_CORRECTION_PASS changed=1 existingRecords="+str(result["existingRecords"]))
        print("NQ_MANAGER_SAVED_CORRECTION_COMPILER_PASS")
        # Database title mismatch: no synthetic replacement of the original
        # reviewed source. The guided path uses the compiled old title.
        from quest_manager_stage import prepare_guided
        from quest_manager_correction_stage import compile_titles
        from quest_manager_test_bundle import verify, STAGED, ROLLBACK, CORRECTION
        import zipfile
        world=reviewed(qid,replacement)
        workspace,inputs,preview=prepare_guided([world,{"id":66001,"status":"Excluded"}],repo=Path.cwd())
        try:
            assert inputs==() and preview["addedRecords"]==[]
            guided=preview["guidedTitleReview"]
            assert guided and guided["binding"]["proposal"]["mode"]=="source-title"
            op=guided["binding"]["proposal"]["records"][0]["operation"]
            assert op=={"field":"name","expected":title,"replacement":replacement}
            bundle=root/"source-title.nqtest.zip"
            try:
                compile_titles(*guided["inputs"],repo=Path.cwd(),confirmed_binding={},bundle_target=bundle)
            except ReviewError:pass
            else:raise AssertionError("Unconfirmed title change accepted")
            assert not bundle.exists()
            result=compile_titles(*guided["inputs"],repo=Path.cwd(),confirmed_binding=guided["binding"],bundle_target=bundle)
            checked=verify(bundle)
            assert result["changedIds"]==[qid] and checked["changedFiles"]==[CORRECTION]
            assert checked["runtimeFiles"]==574 and not checked["installationApproved"]
            with zipfile.ZipFile(bundle) as z:
                for name in z.namelist():
                    if name.startswith(ROLLBACK):
                        rel=name[len(ROLLBACK):];baseline_bytes=(Path.cwd()/rel).read_bytes()
                        assert z.read(name)==baseline_bytes
                        staged=z.read(STAGED+rel)
                        if rel==CORRECTION:assert staged.startswith(baseline_bytes) and len(staged)>len(baseline_bytes)
                        else:assert staged==baseline_bytes
            print("NQ_MANAGER_GUIDED_SOURCE_TITLE_BUNDLE_PASS changed=1 runtimeFiles=574")
        finally:workspace.cleanup()

if __name__=="__main__": main(sys.argv[1])
