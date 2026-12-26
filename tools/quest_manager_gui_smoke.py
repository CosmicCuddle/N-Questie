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
            + insert("quest_template_addon", ADDON_FIELDS+("BreadcrumbForQuestId",), {"ID": 2002}))

def await_review(app):
    deadline = time.monotonic()+8
    while app.busy and time.monotonic() < deadline:
        app.root.update()
        time.sleep(0.02)
    assert not app.busy, "Synthetic review timed out"
    app.root.update()

def exercise_layout(app):
    """Check real mapped widget geometry, including the small-window case."""
    from tkinter import ttk
    root = app.root
    was_withdrawn = root.state() == "withdrawn"
    root.deiconify()
    root.update()
    original_geometry = root.geometry()

    def fits(widget, viewport=None):
        assert widget.winfo_ismapped(), f"Not mapped: {widget}"
        label = widget.cget("text") if isinstance(widget, ttk.Button) else str(widget)
        assert widget.winfo_width() >= widget.winfo_reqwidth(), f"Clipped width: {label}"
        assert widget.winfo_height() >= widget.winfo_reqheight(), f"Clipped height: {label}"
        parent = viewport or widget.master
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        assert x >= parent.winfo_rootx() - 1 and y >= parent.winfo_rooty() - 1, f"Clipped origin: {label}"
        assert x + widget.winfo_width() <= parent.winfo_rootx() + parent.winfo_width() + 1, f"Clipped right edge: {label}"
        assert y + widget.winfo_height() <= parent.winfo_rooty() + parent.winfo_height() + 1, f"Clipped bottom edge: {label}"

    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)

    try:
        for width, height in ((1050, 720), tuple(root.minsize())):
            root.geometry(f"{width}x{height}")
            app.tabs.select(0)
            root.update()
            for button in app.main_actions:
                fits(button)
                fits(button, app.tabs.nametowidget(app.tabs.select()))
            for control in (app.offline_link_check,app.offline_source_check,app.offline_map_button):
                fits(control,app.tabs.nametowidget(app.tabs.select()))
            height_actual = app.result_panes.winfo_height()
            print(f"NQ_MANAGER_GUI_GEOMETRY target={width}x{height} actual={root.winfo_width()}x{root.winfo_height()} "
                  f"minimum={root.minsize()} tabs={app.tabs.winfo_height()} results={height_actual}", flush=True)
            assert height_actual >= 60, "Results have collapsed"
            assert app.result_panes.winfo_rooty() + height_actual <= root.winfo_rooty() + root.winfo_height(), "Results extend outside window"
            app.tabs.select(1)
            root.update()
            advanced_buttons = [w for w in descendants(app.advanced_controls) if isinstance(w, ttk.Button)]
            assert len(advanced_buttons) == 24, "Advanced action missing"
            for button in advanced_buttons:
                app.reveal_advanced(button)
                root.update()
                fits(button, app.advanced_canvas)
            app.tabs.select(0)
            root.update()
            for button in app.main_actions:
                fits(button)
        print("NQ_MANAGER_GUI_LAYOUT_PASS actions=5 advanced=24 sizes=2")
    finally:
        app.tabs.select(0)
        root.geometry(original_geometry)
        if was_withdrawn:
            root.withdraw()
        root.update_idletasks()


def exercise(app):
    exercise_layout(app)
    with tempfile.TemporaryDirectory(prefix="nq-gui-fixture-") as directory:
        folder = Path(directory)
        source = folder / "fixture.sql"
        source.write_text(fixture(), encoding="utf-8")
        before = source.read_bytes()
        app.path.set(str(source))
        app.ids.set("2002, 66001")
        assert app.offline_sources.get()
        with patch("tkinter.filedialog.askopenfilename",return_value=str(folder/"WorldMapArea.dbc")):
            app.offline_map_button.invoke()
        assert app.offline_map_label.get()=="Map DBC: selected"
        with patch("tkinter.messagebox.askyesnocancel",return_value=None):
            app.offline_map_button.invoke()
        assert app.offline_map_path==str(folder/"WorldMapArea.dbc")
        with patch("tkinter.messagebox.askyesnocancel",return_value=False):
            app.offline_map_button.invoke()
        assert not app.offline_map_path and app.offline_map_label.get()=="Map DBC: optional"
        # This fixture intentionally contains only quest rows. Enhanced
        # import must refuse missing source tables rather than silently
        # claim complete evidence. Then exercise explicit basic mode.
        app.run.invoke()
        await_review(app)
        assert not app.records and "not observed" in app.status.get()
        app.offline_sources.set(False)
        app.run.invoke()
        await_review(app)
        assert len(app.records) == 2 and app.records[0]["status"] == "Review required"
        assert app.records[1]["status"] == "Excluded"
        assert app.offline_links.get() and app.records[0]["chainEvidence"]["seed"]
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

        # Real Tk selection dialogue, synthetic proposals and mocked compiler
        # boundary only. Full compiler/package recovery is tested by M0.
        import copy
        from tkinter import ttk
        proposal={"markerApproval":False,"nativeValidation":"pending",
                  "proposedAppend":[{"areaId":1519,"percentX":20.0,"percentY":30.0}],
                  "unresolved":[]}
        def entity(kind,eid,p):
            return {"type":kind,"id":eid,"markerProposals":p}
        conflict=copy.deepcopy(proposal);conflict["proposedAppend"][0]["percentX"]=25.0
        unresolved=copy.deepcopy(proposal);unresolved["unresolved"]=[{"reason":"fixture"}]
        preview={"addedRecords":[920301],"existingRecords":9164,"sourceMarkerReview":{"records":[
            {"entities":[entity("npc",197,proposal),entity("gameobject",1721,proposal),
                         entity("npc",198,proposal),entity("npc",199,unresolved)]},
            {"entities":[entity("npc",197,copy.deepcopy(proposal)),entity("npc",198,conflict)]}]}}
        target=folder/"combined.nqtest.zip"
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        def open_markers():
            app.confirm_marker_bundle((inputs[:4],str(folder),inputs[4],inputs[5],str(target),preview))
            dialog=next(w for w in app.root.winfo_children() if w.winfo_class()=="Toplevel" and w.title()=="Review map markers — private test bundle")
            tree=next(w for w in descendants(dialog) if isinstance(w,ttk.Treeview))
            assert not tree.selection()
            assert [tuple(map(str,tree.item(i,"values")[:2])) for i in tree.get_children()]==[("gameobject","1721"),("npc","197")]
            buttons={w.cget("text"):w for w in descendants(dialog) if isinstance(w,ttk.Button)}
            return dialog,tree,buttons
        with patch("quest_manager_stage.compile_review") as runner:
            dialog,tree,buttons=open_markers()
            buttons["Cancel"].invoke()
            runner.assert_not_called()
            assert not target.exists()
        with (patch("quest_manager_stage.compile_review",return_value=preview) as runner,
              patch("quest_manager_test_bundle.verify",return_value={"changedFiles":["quest.lua","marker.lua"]}),
              patch("tkinter.messagebox.askyesno",return_value=True)):
            dialog,tree,buttons=open_markers()
            tree.selection_set("1")
            tree.event_generate("<<TreeviewSelect>>")
            app.root.update_idletasks()
            buttons["Build test package"].invoke()
            await_review(app)
            runner.assert_called_once_with(*inputs[:4],repo=str(folder),git_exe=inputs[4],lua_exe=inputs[5],
                bundle_target=str(target),marker_selection=[{"kind":"npc","id":197,"proposal":proposal}])
            assert "1 marker entities" in app.status.get()
        with (patch("quest_manager_stage.compile_review",return_value=preview) as runner,
              patch("quest_manager_test_bundle.verify",return_value={"changedFiles":["quest.lua"]}),
              patch("tkinter.messagebox.askyesno",return_value=True)):
            dialog,tree,buttons=open_markers()
            buttons["Build test package"].invoke()
            await_review(app)
            runner.assert_called_once_with(*inputs[:4],repo=str(folder),git_exe=inputs[4],lua_exe=inputs[5],
                bundle_target=str(target),marker_selection=None)
        assert app.records[0]==row and len(app.drafts)==1 and not target.exists()
        print("NQ_MANAGER_GUI_MARKER_SELECTION_PASS selected=1 questOnly=1 cancelled=1")
        # Saved compiler setup should bypass checkout/Git/Lua file prompts.
        # No real tools or user profile are accessed by this packaged smoke.
        app.drafts.clear();app.show()
        pinned={"checkout":str(folder),"git":inputs[4],"lua":inputs[5],"revision":"a"*40,
                "gitSha256":"b"*64,"luaSha256":"c"*64}
        with (patch("quest_manager_bundled.locate",return_value=None),
              patch("quest_manager_toolchain.load",return_value=pinned) as load_setup,
              patch("quest_manager_toolchain.validate",return_value=(str(folder),inputs[4],inputs[5])),
              patch("quest_manager_toolchain.capture",return_value=pinned),
              patch("quest_manager_stage.prepare_guided",side_effect=ReviewError("Synthetic guided preparation refusal")) as runner,
              patch("tkinter.filedialog.askdirectory") as choose_checkout,
              patch("tkinter.filedialog.askopenfilename") as choose_tool,
              patch("tkinter.filedialog.asksaveasfilename",return_value=str(target)),
              patch("tkinter.messagebox.askyesno",return_value=True)):
            app.guided_button.invoke()
            await_review(app)
            load_setup.assert_called_once_with()
            choose_checkout.assert_not_called();choose_tool.assert_not_called()
            runner.assert_called_once_with(app.records,repo=str(folder),git_exe=inputs[4],lua_exe=inputs[5])
            assert app.status.get()=="Synthetic guided preparation refusal" and not target.exists()
        with (patch("quest_manager_toolchain.forget") as forget_setup,
              patch("tkinter.messagebox.askyesno",return_value=True)):
            app.reset_compiler_button.invoke()
            forget_setup.assert_called_once_with()
            assert app.guided_settings is None and not app.guided_remember
        print("NQ_MANAGER_GUI_SAVED_COMPILER_PASS reused=1 reset=1 setupDialogs=0")
        embedded={"checkout":str(folder),"lua":inputs[5],"baselineSha256":"a"*64,"compilerSha256":"b"*64}
        with (patch("quest_manager_bundled.locate",return_value=embedded),
              patch("quest_manager_bundled.recheck"),
              patch("quest_manager_toolchain.load") as load_setup,
              patch("quest_manager_stage.prepare_guided",side_effect=ReviewError("Synthetic portable preparation refusal")) as runner,
              patch("tkinter.filedialog.askdirectory") as choose_checkout,
              patch("tkinter.filedialog.askopenfilename") as choose_tool,
              patch("tkinter.filedialog.asksaveasfilename",return_value=str(target)),
              patch("tkinter.messagebox.askyesno",return_value=True)):
            app.guided_button.invoke()
            await_review(app)
            load_setup.assert_not_called();choose_checkout.assert_not_called();choose_tool.assert_not_called()
            runner.assert_called_once_with(app.records,repo=str(folder),lua_exe=inputs[5],baseline_sha="a"*64)
            assert app.status.get()=="Synthetic portable preparation refusal" and not target.exists()
        print("NQ_MANAGER_GUI_BUNDLED_COMPILER_ROUTE_PASS setupDialogs=0")


