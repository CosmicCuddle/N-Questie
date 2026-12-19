"""Exercise full repository baseline assembly; only synthetic quest data."""
import tempfile
import shutil
import zipfile
from pathlib import Path
from quest_manager_package import ROOTS, REQUIRED, PREFIX, build, verify
from quest_manager_editor import Drafts
from test_quest_manager_ordinary import fixture
from test_quest_manager_effective_titles import fixture_log

def main():
    with tempfile.TemporaryDirectory(prefix="nq-full-package-") as directory:
        root=Path(directory);baseline=root/"Questie-335";baseline.mkdir()
        for name in REQUIRED: shutil.copy2(name,baseline/name)
        for name in ROOTS: shutil.copytree(name,baseline/name)
        log=root/"synthetic.log";log.write_text(fixture_log(),encoding="utf-8")
        out=root/"review.nqreview.zip"
        result=build(baseline,out,[fixture(920301,"npc"),fixture(920302,"item"),fixture(920303,"gameobject")],Drafts(),log)
        assert result==verify(out) and result["baselineFiles"]>500
        with zipfile.ZipFile(out) as archive:
            for path in baseline.rglob("*"):
                if path.is_file():
                    assert archive.read(PREFIX+path.relative_to(baseline).as_posix())==path.read_bytes()
        print(f"NQ_MANAGER_FULL_REVIEW_ZIP_PASS baselineFiles={result['baselineFiles']} bytes={out.stat().st_size}")

if __name__=="__main__": main()
