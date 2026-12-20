"""Packaged Tk workflow checks with synthetic local files only."""
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS
from quest_manager_editor import original

def fixture():
    def insert(table, fields, data):
        quote = chr(96)
        values = ",".join(chr(39)+str(data.get(k, 0))+chr(39) if k.startswith("Log")
                          else str(data.get(k, 0)) for k in fields)
        columns = ",".join(quote+k+quote for k in fields)
        return f"INSERT INTO {quote}{table}{quote} ({columns}) VALUES" + chr(10) + "(" + values + ");" + chr(10)
    return (insert("quest_template", QUEST_FIELDS, {"ID": 2002, "LogTitle": "Synthetic quest",
                  "LogDescription": "Fixture only", "MinLevel": 1, "QuestLevel": 1,
                  "RequiredItemId1": 7, "RequiredItemCount1": 2})
            + insert("quest_template_addon", ADDON_FIELDS, {"ID": 2002}))

def await_review(app):
    deadline = time.monotonic()+8
    while app.busy and time.monotonic() < deadline:
        app.root.update()
        time.sleep(0.02)
    assert not app.busy, "Synthetic review timed out"
    app.root.update()

def exercise(app):
    with tempfile.TemporaryDirectory(prefix="nq-gui-fixture-") as directory:
        folder = Path(directory)
        source = folder / "fixture.sql"
        source.write_text(fixture(), encoding="utf-8")
        before = source.read_bytes()
        app.path.set(str(source))
        app.ids.set("2002, 66001")
        app.run.invoke()
        await_review(app)
        assert len(app.records) == 2 and app.records[0]["status"] == "Review required"
        assert app.records[1]["status"] == "Excluded"
        app.tree.selection_set("0")
        app.show()
        assert str(app.edit.cget("state")) == "normal"
        row = app.records[0]
        # Exercise draft persistence through actual GUI buttons. Editing
        # fields is programmatic; native dialog keyboard QA remains separate.
        app.drafts.put(row, dict(original(row), LogTitle="Edited synthetic title"))
        app.show()
        saved = folder / "saved.nqdraft.json"
        archive = folder / "backup.nqbackup.json"
        recovered = folder / "recovered.nqdraft.json"
        with patch("tkinter.messagebox.askyesno", return_value=True):
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(saved)):
                app.save_drafts_button.invoke()
            assert saved.is_file()
            app.drafts.clear()
            app.show()
            with patch("tkinter.filedialog.askopenfilename", return_value=str(saved)):
                app.open_drafts_button.invoke()
            assert app.drafts.get(row)["fields"]["LogTitle"] == "Edited synthetic title"
            with (patch("tkinter.filedialog.askopenfilename", return_value=str(saved)),
                  patch("tkinter.filedialog.asksaveasfilename", return_value=str(archive))):
                app.backup_button.invoke()
            assert archive.is_file()
            with (patch("tkinter.filedialog.askopenfilename", return_value=str(archive)),
                  patch("tkinter.filedialog.asksaveasfilename", return_value=str(recovered))):
                app.restore_button.invoke()
            assert recovered.read_bytes() == saved.read_bytes()
            app.path.set(str(folder / "missing.sql"))
            app.run.invoke()
            await_review(app)
            assert app.records[0] == row and len(app.drafts) == 1
            assert app.drafts.get(row)["fields"]["LogTitle"] == "Edited synthetic title"
        assert source.read_bytes() == before
        assert app.tree.set("0", "status") == "Local draft"
        # Exercise master revision controls, including exact-parent editing.
        first = folder / "master-one.nqmaster.json"
        second = folder / "master-two.nqmaster.json"
        with (patch("tkinter.messagebox.askyesno", return_value=True),
              patch("tkinter.messagebox.askyesnocancel", return_value=False),
              patch("tkinter.filedialog.asksaveasfilename", return_value=str(first))):
            app.master_save_button.invoke()
            await_review(app)
        assert first.is_file()
        first_bytes = first.read_bytes()
        app.ids.set("2002")
        with (patch("tkinter.messagebox.askyesno", return_value=True),
              patch("tkinter.filedialog.askopenfilename", return_value=str(first))):
            app.master_open_button.invoke()
            await_review(app)
        assert len(app.records) == 1 and app.master_parent
        row = app.records[0]
        assert app.drafts.get(row)["fields"]["LogTitle"] == "Edited synthetic title"
        app.drafts.put(row, dict(original(row), LogTitle="Revised master title"))
        app.show()
        with (patch("tkinter.messagebox.askyesno", return_value=True),
              patch("tkinter.messagebox.askyesnocancel", return_value=True),
              patch("tkinter.filedialog.askopenfilename", return_value=str(first)),
              patch("tkinter.filedialog.asksaveasfilename", return_value=str(second))):
            app.master_save_button.invoke()
            await_review(app)
        from quest_manager_master import load
        doc, _ = load(second)
        assert doc["revision"] == 2
        assert doc["records"][0]["proposedOverrides"]["LogTitle"]["after"] == "Revised master title"
        assert not doc["records"][0]["approvedOverrides"]
        assert first.read_bytes() == first_bytes
        assert (folder / (second.name + ".previous.nqmaster.json")).read_bytes() == first_bytes
        # Actual packaged GUI routing; external compiler execution is
        # exercised separately by the real Linux M0 integration.
        from quest_manager_editor import ReviewError
        report_path=folder/"compiler.nqcompile.json"
        inputs=[str(folder/name) for name in ("staging.nqapproval.json","master.nqmaster.json","review.nqreview.zip","evidence.log","git.exe","lua.exe")]
        def invoke_compiler():
            with (patch("tkinter.filedialog.askopenfilename",side_effect=inputs),
                  patch("tkinter.filedialog.askdirectory",return_value=str(folder)),
                  patch("tkinter.filedialog.asksaveasfilename",return_value=str(report_path)),
                  patch("tkinter.messagebox.askyesno",return_value=True)):
                app.compiler_button.invoke()
                await_review(app)
        with patch("quest_manager_stage.save_report",side_effect=ReviewError("Synthetic compiler refusal")) as runner:
            invoke_compiler()
            runner.assert_called_once_with(str(report_path),*inputs[:4],repo=str(folder),git_exe=inputs[4],lua_exe=inputs[5])
        assert app.status.get()=="Synthetic compiler refusal"
        assert not report_path.exists() and app.records[0]==row and len(app.drafts)==1
        with patch("quest_manager_stage.save_report",return_value={"addedRecords":[920301],"existingRecords":9164}) as runner:
            invoke_compiler()
            runner.assert_called_once()
        assert "No installation approval" in app.status.get()
        assert app.records[0]==row and len(app.drafts)==1
        assert str(app.compiler_button.cget("state"))=="normal"
