"""Packaged executable smoke test: real local compilation, synthetic data only."""
from pathlib import Path
import tempfile
from unittest.mock import patch
import quest_manager_bundled as bundled
import quest_manager_stage as stage
from quest_manager_stage_integration import fixtures,IDS
from quest_manager_effective_integration import reviewed
from quest_manager_test_bundle import verify,DATA,CORRECTION

def exercise():
    embedded=bundled.locate()
    assert embedded,"Expected embedded portable resources"
    with tempfile.TemporaryDirectory(prefix="nq-packaged-compile-") as folder:
        target=Path(folder)/"synthetic.nqtest.zip"
        records=fixtures()+[reviewed(6,"Synthetic packaged title"),{"id":66001,"status":"Excluded"}]
        args={"repo":embedded["checkout"],"lua_exe":embedded["lua"],"baseline_sha":embedded["baselineSha256"]}
        with patch("quest_manager_stage.git",side_effect=AssertionError("Unexpected external Git")):
            workspace,inputs,report=stage.prepare_guided(records,**args)
            try:
                assert report["addedRecords"]==list(IDS)
                assert report["guidedTitleReview"]["binding"]["proposal"]["records"][0]["id"]==6
                bundled.recheck(embedded)
                result=stage.compile_review(*inputs,**args,bundle_target=target,title_review=report["guidedTitleReview"])
                assert result["titleStaging"]["changedIds"]==[6]
                checked=verify(target)
                assert checked["runtimeFiles"]==574 and checked["changedFiles"]==sorted([DATA,CORRECTION])
                assert not checked["installationApproved"]
                bundled.recheck(embedded)
            finally:workspace.cleanup()
    return 0
