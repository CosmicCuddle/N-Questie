"""NAXX Quest Manager — first working offline review slice."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from quest_manager_review import parse_ids, read_snapshot, preview, ReviewError
from quest_manager_db import ConnectionInput, read_world
from quest_manager_chains import review_snapshot as review_linked_snapshot
from quest_manager_coordinates import attach as attach_map_evidence
import quest_manager_profiles as profiles
from quest_manager_editor import Drafts, original, draft, SLOTS
import quest_manager_draft_file as draft_file
import quest_manager_generate as candidate_generator
import quest_manager_correction_review as correction_review
import quest_manager_correction_stage as correction_stage
import quest_manager_backup as recovery
import quest_manager_addon_backup as addon_backup
import quest_manager_objective_review as objective_review
import quest_manager_master as master
import quest_manager_ordinary as ordinary
import quest_manager_package as review_package
import quest_manager_approval as approval
import quest_manager_stage as compiler_stage
import quest_manager_test_bundle as test_bundle
import quest_manager_toolchain as toolchain
import quest_manager_bundled as bundled
from quest_manager_source_audit import review_lines as source_review_lines


class App:
    def __init__(self, root):
        self.root = root
        root.title("NAXX Quest Manager — Development")
        root.geometry("1050x720")
        root.minsize(760, 520)
        root.configure(bg="#17212c")
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.busy = False
        self.records = []
        self.drafts = Drafts()
        self.pending_profile = None
        self.master_parent = None
        self.guided_settings = None
        self.guided_remember = False
        self.path = tk.StringVar()
        self.ids = tk.StringVar()
        self.offline_links = tk.BooleanVar(value=True)
        self.offline_sources = tk.BooleanVar(value=True)
        self.offline_map_path = ""
        self.offline_map_label = tk.StringVar(value="Map DBC: optional")
        self.status = tk.StringVar(value="Enter quest IDs, then read your world database or choose an offline export.")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 12), background="#17212c", foreground="#f2f5f8")
        style.configure("TEntry", fieldbackground="#263748", foreground="#f2f5f8", insertcolor="white")
        style.configure("TButton", padding=9, background="#31465a")
        style.map("TButton", background=[("active", "#456581")])
        style.configure("Treeview", background="#263748", fieldbackground="#263748",
                        foreground="#f2f5f8", rowheight=32)
        style.configure("Treeview.Heading", background="#31465a", foreground="#f2f5f8")
        panel = ttk.Frame(root, padding=18)
        panel.pack(fill="both", expand=True)
        # Reserve natural height for controls; only the results region expands.
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(4, weight=1, minsize=120)
        heading = ttk.Label(panel, text="NAXX Quest Manager", font=("Segoe UI", 20, "bold"))
        heading.grid(row=0, column=0, sticky="w")
        subtitle = ttk.Label(panel, text="Read quests from your world database. Prepare updates locally; no server writes.", wraplength=700)
        subtitle.grid(row=1, column=0, sticky="ew", pady=(2, 8))
        style.configure("TNotebook", background="#17212c", borderwidth=0)
        style.configure("TNotebook.Tab", background="#31465a", foreground="#f2f5f8", padding=(12, 6))
        style.map("TNotebook.Tab", background=[("selected","#456581")], foreground=[("selected","#ffffff")])
        tabs = ttk.Notebook(panel)
        tabs.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        main = ttk.Frame(tabs, padding=8)
        advanced_page = ttk.Frame(tabs, padding=8)
        tabs.add(main, text="Import quests")
        tabs.add(advanced_page, text="Advanced tools")
        self.tabs = tabs
        # Keep the advanced page's requested height bounded. Its content may
        # grow with DPI, but it must not determine the notebook's natural size.
        advanced_page.columnconfigure(0, weight=1)
        advanced_page.rowconfigure(0, weight=1)
        canvas = tk.Canvas(advanced_page, width=1, height=160, bg="#17212c",
                           highlightthickness=0, borderwidth=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        advanced_scroll = ttk.Scrollbar(advanced_page, orient="vertical", command=canvas.yview)
        advanced_scroll.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=advanced_scroll.set)
        advanced = ttk.Frame(canvas)
        advanced_window = canvas.create_window(0, 0, anchor="nw", window=advanced)
        advanced.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(advanced_window, width=event.width))
        self.advanced_canvas = canvas
        self.advanced_controls = advanced
        file_row = ttk.Frame(main)
        file_row.pack(fill="x")
        ttk.Entry(file_row, textvariable=self.path).pack(side="left", fill="x", expand=True)
        ttk.Button(file_row, text="Choose export", command=self.choose).pack(side="left", padx=(8, 0))
        ttk.Label(main, text="Quest IDs or ranges (paste up to 100)").pack(anchor="w", pady=(12, 2))
        ttk.Entry(main, textvariable=self.ids).pack(fill="x")
        options = ttk.Frame(main)
        options.pack(fill="x", pady=(4, 0))
        self.offline_link_check = ttk.Checkbutton(options, text="Include linked quests", variable=self.offline_links)
        self.offline_link_check.pack(side="left")
        self.offline_source_check = ttk.Checkbutton(options, text="Collect supporting data", variable=self.offline_sources)
        self.offline_source_check.pack(side="left", padx=(12, 0))
        self.offline_map_button = ttk.Button(options, textvariable=self.offline_map_label, command=self.choose_offline_map)
        self.offline_map_button.pack(side="right", padx=(8, 0))
        buttons = ttk.Frame(main)
        buttons.pack(fill="x", pady=(8, 4))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        buttons.columnconfigure(2, weight=0)
        self.run = ttk.Button(buttons, text="Review selected quests", command=self.start)
        self.run.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(4, 0), pady=(0, 4))
        self.direct = ttk.Button(buttons, text="Read database", command=self.start_direct)
        self.direct.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 4))
        self.catalogue_button = ttk.Button(advanced,text="Scan catalogue",command=self.start_catalogue)
        self.catalogue_button.pack(fill="x", pady=2)
        self.reset_compiler_button=ttk.Button(advanced,text="Forget / change compiler setup",command=self.reset_guided_setup)
        self.reset_compiler_button.pack(fill="x", pady=2)
        self.edit = ttk.Button(buttons, text="Edit selected quest", command=self.edit_selected, state="disabled")
        self.edit.grid(row=1, column=1, sticky="ew", padx=4, pady=(0, 4))
        self.stop = ttk.Button(buttons, text="Cancel", command=self.cancel.set, state="disabled")
        self.stop.grid(row=1, column=2, sticky="ew", padx=(4, 0), pady=(0, 4))
        self.guided_button = ttk.Button(buttons, text="Prepare N-Questie update",
                                        command=self.start_guided, state="disabled")
        self.guided_button.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(0, 4))
        self.main_actions = (self.direct, self.run, self.guided_button, self.edit, self.stop)
        draft_buttons = ttk.Frame(advanced)
        draft_buttons.pack(fill="x", pady=(0, 8))
        self.save_drafts_button = ttk.Button(draft_buttons, text="Save drafts to file",
                                             command=self.save_drafts, state="disabled")
        self.save_drafts_button.pack(fill="x", pady=2)
        self.open_drafts_button = ttk.Button(draft_buttons, text="Open saved drafts",
                                             command=self.open_drafts, state="disabled")
        self.open_drafts_button.pack(fill="x", pady=2)
        self.generate_button = ttk.Button(draft_buttons, text="Generate title candidate",
                                          command=self.generate_candidate, state="disabled")
        self.generate_button.pack(fill="x", pady=2)
        self.objective_review_button = ttk.Button(draft_buttons, text="Validate objectives", command=self.review_objectives, state="disabled")
        self.objective_review_button.pack(fill="x", pady=2)
        self.correction_review_button = ttk.Button(draft_buttons,text="Correction proposals",command=self.review_correction)
        self.correction_review_button.pack(fill="x", pady=2)
        self.correction_compile_button = ttk.Button(draft_buttons,text="Validate title proposal",command=self.compile_correction)
        self.correction_compile_button.pack(fill="x", pady=2)
        ordinary_buttons = ttk.Frame(advanced)
        ordinary_buttons.pack(fill="x", pady=(0, 8))
        self.ordinary_button = ttk.Button(ordinary_buttons, text="Generate ordinary quest candidates", command=self.generate_ordinary, state="disabled")
        self.ordinary_button.pack(fill="x", pady=2)
        self.package_button = ttk.Button(ordinary_buttons, text="Build offline review ZIP", command=self.build_package, state="disabled")
        self.package_button.pack(fill="x", pady=2)
        self.verify_package_button = ttk.Button(ordinary_buttons, text="Verify review ZIP", command=self.verify_package)
        self.verify_package_button.pack(fill="x", pady=2)
        self.approval_button = ttk.Button(ordinary_buttons, text="Confirm staging review", command=self.inspect_approval)
        self.approval_button.pack(fill="x", pady=2)
        compiler_buttons = ttk.Frame(advanced)
        compiler_buttons.pack(fill="x", pady=(0,8))
        self.compiler_button = ttk.Button(compiler_buttons, text="Validate confirmed staging with compiler", command=self.compile_staging)
        self.compiler_button.pack(fill="x", pady=2)
        self.test_bundle_button = ttk.Button(compiler_buttons, text="Build validated test bundle", command=lambda: self.compile_staging(test_output=True))
        self.test_bundle_button.pack(fill="x", pady=2)
        self.verify_test_button = ttk.Button(compiler_buttons, text="Verify test bundle", command=self.verify_test_bundle)
        self.verify_test_button.pack(fill="x", pady=2)
        self.recover_test_button = ttk.Button(compiler_buttons, text="Recover test / rollback copy", command=self.recover_test_bundle)
        self.recover_test_button.pack(fill="x", pady=2)
        backup_buttons = ttk.Frame(advanced)
        backup_buttons.pack(fill="x", pady=(0, 8))
        self.backup_button = ttk.Button(backup_buttons, text="Back up saved file", command=self.backup_file)
        self.backup_button.pack(fill="x", pady=2)
        self.restore_button = ttk.Button(backup_buttons, text="Restore backup to new file", command=self.restore_file)
        self.restore_button.pack(fill="x", pady=2)
        self.addon_backup_button = ttk.Button(backup_buttons, text="Back up addon folder", command=self.backup_addon)
        self.addon_backup_button.pack(fill="x", pady=2)
        self.addon_restore_button = ttk.Button(backup_buttons, text="Recover addon folder", command=self.restore_addon)
        self.addon_restore_button.pack(fill="x", pady=2)

        sv_buttons = ttk.Frame(advanced)
        sv_buttons.pack(fill="x", pady=(0, 8))
        self.sv_backup_button = ttk.Button(sv_buttons, text="Back up SavedVariables", command=self.backup_sv)
        self.sv_backup_button.pack(fill="x", pady=2)
        self.sv_restore_button = ttk.Button(sv_buttons, text="Recover SavedVariables", command=self.restore_sv)
        self.sv_restore_button.pack(fill="x", pady=2)
        self.master_save_button = ttk.Button(sv_buttons, text="Save master revision", command=self.save_master, state="disabled")
        self.master_save_button.pack(fill="x", pady=2)
        self.master_open_button = ttk.Button(sv_buttons, text="Open master quests", command=self.open_master)
        self.master_open_button.pack(fill="x", pady=2)
        status_label = ttk.Label(panel, textvariable=self.status, wraplength=700)
        status_label.grid(row=3, column=0, sticky="ew")
        panes = ttk.Panedwindow(panel, orient="vertical")
        panes.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        self.result_panes = panes
        def wrap_labels(event):
            width = max(200, event.width - 36)
            subtitle.configure(wraplength=width)
            status_label.configure(wraplength=width)
        panel.bind("<Configure>", wrap_labels)
        listing = ttk.Frame(panes)
        panes.add(listing, weight=1)
        self.tree = ttk.Treeview(listing, columns=("id", "name", "status"), show="headings", height=3, selectmode="browse")
        for key, width in (("id", 100), ("name", 400), ("status", 200)):
            self.tree.heading(key, text=key.title())
            self.tree.column(key, width=width)
        scroll = ttk.Scrollbar(listing, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.show)
        detail = ttk.Frame(panes)
        panes.add(detail, weight=2)
        self.raw_details = tk.BooleanVar(value=False)
        ttk.Checkbutton(detail,text="Show technical data",variable=self.raw_details,command=self.show).pack(anchor="w")
        self.details = tk.Text(detail, wrap="word", bg="#101923", fg="#f2f5f8",
                               font=("Segoe UI", 12), width=40, height=4, padx=10, pady=10, state="disabled")
        scroll = ttk.Scrollbar(detail, command=self.details.yview)
        self.details.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.details.pack(fill="both", expand=True)
        def advanced_wheel(event):
            if event.delta:
                canvas.yview_scroll(-max(1, abs(event.delta) // 120) * (1 if event.delta > 0 else -1), "units")
            return "break"

        def reveal_advanced(widget):
            # Scroll keyboard-focused tools into the viewport without invoking
            # any action. The requested sizes are available after geometry settles.
            top = widget.winfo_rooty() - advanced.winfo_rooty()
            bottom = top + widget.winfo_height()
            viewport_top = canvas.canvasy(0)
            viewport_height = canvas.winfo_height()
            total = max(1, advanced.winfo_reqheight())
            if top < viewport_top:
                canvas.yview_moveto(max(0, top / total))
            elif bottom > viewport_top + viewport_height:
                canvas.yview_moveto(max(0, (bottom - viewport_height) / total))

        def bind_advanced(widget):
            widget.bind("<MouseWheel>", advanced_wheel, add="+")
            if isinstance(widget, ttk.Button):
                widget.bind("<FocusIn>", lambda event: reveal_advanced(event.widget), add="+")
            for child in widget.winfo_children():
                bind_advanced(child)

        bind_advanced(advanced)
        canvas.bind("<MouseWheel>", advanced_wheel)
        self.reveal_advanced = reveal_advanced

        def minimum_layout():
            # Measure after Tk has processed requested sizes for all children.
            # Count the status row and all grid padding, and reserve 120 px
            # for results independently of the text widget's requested size.
            control_height = sum(widget.winfo_reqheight()
                                 for widget in (heading, subtitle, tabs, status_label))
            advanced_width = max(widget.winfo_reqwidth() for widget in advanced.winfo_children())
            control_width = max(main.winfo_reqwidth() + 40,
                                heading.winfo_reqwidth() + 36, advanced_width + 80)
            root.minsize(max(760, control_width), max(520, control_height + 182))
        root.update_idletasks()
        minimum_layout()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def choose(self):
        chosen = filedialog.askopenfilename(filetypes=[("World exports", "*.sql *.zip"), ("All files", "*.*")])
        if chosen:
            self.path.set(chosen)

    def choose_offline_map(self):
        if self.busy:
            return
        if self.offline_map_path:
            choice = messagebox.askyesnocancel("Offline map data", "Choose a different WorldMapArea.dbc?\nYes: choose another file.\nNo: clear the map selection.", parent=self.root)
            if choice is None:
                return
            if not choice:
                self.offline_map_path = ""
                self.offline_map_label.set("Map DBC: optional")
                return
        chosen = filedialog.askopenfilename(parent=self.root, title="Choose matching local WorldMapArea.dbc", filetypes=[("Client DBC", "*.dbc")])
        if chosen:
            self.offline_map_path = chosen
            self.offline_map_label.set("Map DBC: selected")

    def start(self):
        if self.busy:
            return
        try:
            ids = parse_ids(self.ids.get())
            path = self.path.get()
            if not path:
                raise ReviewError("Choose a local world export first.")
        except ReviewError as error:
            self.status.set(str(error))
            return
        follow_links = self.offline_links.get()
        collect_sources = self.offline_sources.get()
        map_dbc = self.offline_map_path if collect_sources else None
        if self.confirm_replace():
            self.launch(lambda: review_linked_snapshot(ids, path, self.cancel.is_set,
                discover_chain=follow_links, collect_sources=collect_sources, map_dbc=map_dbc))

    def start_catalogue(self):
        if self.busy: return
        master=filedialog.askopenfilename(parent=self.root,title="Choose private master revision",filetypes=[("Quest master","*.nqmaster.json")])
        if not master: return
        evidence=filedialog.askopenfilename(parent=self.root,title="Choose complete compiled M0 evidence",filetypes=[("Validation log","*.log *.txt")])
        if not evidence: return
        self.start_direct(catalogue_inputs=(master,evidence))

    def start_direct(self,catalogue_inputs=None):
        if self.busy:
            return
        try:
            ids = [] if catalogue_inputs is not None else parse_ids(self.ids.get())
        except ReviewError as error:
            self.status.set(str(error))
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Read-only catalogue comparison" if catalogue_inputs else "Read-only world connection")
        dialog.transient(self.root)
        dialog.grab_set()
        values = {}
        for row, (key, label, default) in enumerate((
            ("host", "Certificate-matching host", ""), ("port", "Port", "3306"),
            ("database", "World database", "acore_world"), ("user", "Dedicated SELECT-only user", ""),
            ("ca", "Trusted CA certificate", ""), ("password", "Password", "")
        )):
            ttk.Label(dialog, text=label).grid(row=row, column=0, padx=12, pady=6, sticky="w")
            entry = ttk.Entry(dialog, width=42, show="*" if key=="password" else "")
            entry.insert(0, default)
            entry.grid(row=row, column=1, padx=12, pady=6, sticky="ew")
            values[key] = entry
            if key=="ca":
                def browse_ca():
                    path = filedialog.askopenfilename(parent=dialog, filetypes=[("Certificates", "*.pem *.crt *.cer"), ("All files", "*.*")])
                    if path:
                        values["ca"].delete(0, "end")
                        values["ca"].insert(0, path)
                ttk.Button(dialog, text="Browse", command=browse_ca).grid(row=row, column=2, padx=6)
        ttk.Label(dialog, text="Local WorldMapArea.dbc (optional)").grid(row=6, column=0, padx=12, pady=6, sticky="w")
        dbc = ttk.Entry(dialog, width=42)
        dbc.grid(row=6, column=1, padx=12, pady=6, sticky="ew")
        def browse_dbc():
            path = filedialog.askopenfilename(parent=dialog, filetypes=[("Client DBC", "*.dbc")])
            if path:
                dbc.delete(0, "end")
                dbc.insert(0, path)
        ttk.Button(dialog, text="Browse", command=browse_dbc).grid(row=6, column=2, padx=6)
        message = tk.StringVar(value="Use a dedicated read-only TEST world account. Saving is optional.")
        remember = tk.BooleanVar(value=False)
        loaded = [None]
        def load_saved():
            try:
                saved = profiles.load()
            except ReviewError as error:
                message.set(str(error))
                return
            loaded[0] = saved
            for key, entry in values.items():
                entry.delete(0, "end")
                entry.insert(0, str(getattr(saved, key)))
            message.set("Saved connection loaded. Verify access again before use.")
        def forget_saved():
            if not messagebox.askyesno("Forget saved connection",
                                      "Remove the saved connection from this Windows account?",
                                      parent=dialog):
                return
            try:
                profiles.forget()
            except ReviewError as error:
                message.set(str(error))
                return
            loaded[0] = None
            values["password"].delete(0, "end")
            remember.set(False)
            message.set("Saved connection removed. No server changes.")
        profile_state = "normal" if profiles.supported() else "disabled"
        ttk.Button(dialog, text="Load saved connection", command=load_saved,
                   state=profile_state).grid(row=7, column=0, padx=8, pady=6)
        ttk.Button(dialog, text="Forget saved connection", command=forget_saved,
                   state=profile_state).grid(row=7, column=1, padx=8, pady=6)
        ttk.Checkbutton(dialog, text="Save / replace connection after successful review (Windows protected)",
                        variable=remember, state=profile_state).grid(row=8, column=0, columnspan=3,
                                                                      sticky="w", padx=12, pady=6)
        discover_chain = tk.BooleanVar(value=catalogue_inputs is None)
        ttk.Checkbutton(dialog, text="Automatically include linked quests for review (up to 100, read-only)", variable=discover_chain,state="disabled" if catalogue_inputs is not None else "normal").grid(row=9,column=0,columnspan=3,sticky="w",padx=12,pady=6)
        ttk.Label(dialog, textvariable=message, wraplength=520).grid(row=10, column=0, columnspan=3, padx=12, pady=8)
        def submit():
            try:
                data = {key: entry.get() for key, entry in values.items()}
                data["port"] = int(data["port"])
                profile = ConnectionInput(**data)
                profile.validate()
            except (ReviewError, ValueError):
                message.set("Check host, port, database, read-only user, password and CA file.")
                return
            if profiles.requires_reentry(profile, loaded[0]):
                values["password"].delete(0, "end")
                loaded[0] = None
                message.set("Connection details changed. Re-enter the password for this endpoint.")
                return
            if catalogue_inputs is None and not self.confirm_replace(parent=dialog):
                return
            self.pending_profile = profile if catalogue_inputs is None and remember.get() and profiles.supported() else None
            loaded[0] = None
            values["password"].delete(0, "end")
            dbc_path = dbc.get().strip()
            follow_links = discover_chain.get()
            dialog.destroy()
            def operation():
                records = read_world(profile, ids, self.cancel.is_set, discover_chain=follow_links, catalogue_inputs=catalogue_inputs)
                if catalogue_inputs is not None: return records
                if dbc_path:
                    attach_map_evidence(records, dbc_path, self.cancel.is_set)
                return records
            self.launch(operation,catalogue_preview=catalogue_inputs is not None)
        ttk.Button(dialog, text="Verify access and review", command=submit).grid(row=11, column=1, pady=12)
        ttk.Button(dialog, text="Cancel", command=dialog.destroy).grid(row=11, column=0, pady=12)

    def show_catalogue(self,report):
        dialog=tk.Toplevel(self.root);dialog.title("Private catalogue comparison");dialog.geometry("900x620")
        dialog.transient(self.root);dialog.grab_set()
        counts=report["counts"]
        ttk.Label(dialog,text=f"Master revision {report['masterRevision']}; observed {report['observed']} quests. New candidates: {counts['newCandidates']}; changed: {counts['changed']}; missing: {counts['missing']}; protected: {counts['protected']}.",wraplength=850).pack(padx=12,pady=8)
        ttk.Label(dialog,text="Selected template fields only. No deletion or gameplay approval. Select up to 100 candidates to populate the import IDs.",wraplength=850).pack(padx=12,pady=6)
        frame=ttk.Frame(dialog);frame.pack(fill="both",expand=True,padx=12,pady=8)
        tree=ttk.Treeview(frame,columns=("id","title","status"),show="headings",selectmode="extended")
        for col,width in (("id",90),("title",330),("status",380)): tree.heading(col,text=col.title());tree.column(col,width=width)
        scroll=ttk.Scrollbar(frame,command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");tree.pack(fill="both",expand=True)
        rows={str(r["id"]):r for r in report["records"]}
        for key,r in rows.items(): tree.insert("","end",iid=key,values=(r["id"],r["title"],r["status"]))
        detail=tk.StringVar(value="Select a row to see changed fields.")
        ttk.Label(dialog,textvariable=detail,wraplength=850).pack(padx=12,pady=6)
        def describe(_event):
            selection=tree.selection()
            if len(selection)==1: detail.set(", ".join(rows[selection[0]]["fields"]) or rows[selection[0]]["status"])
            else: detail.set(f"{len(selection)} selected.")
        tree.bind("<<TreeviewSelect>>",describe)
        def choose():
            selected=[rows[k] for k in tree.selection()]
            if not 1<=len(selected)<=100 or not all(r["selectable"] for r in selected):
                detail.set("Choose 1–100 new or changed candidates. Missing records cannot be automatically imported.");return
            self.ids.set(", ".join(str(r["id"]) for r in selected));dialog.destroy()
            self.status.set("Candidate IDs ready. Use Read database to review; existing drafts retained.")
        buttons=ttk.Frame(dialog);buttons.pack(fill="x",padx=12,pady=8)
        ttk.Button(buttons,text="Use selected IDs",command=choose).pack(side="left")
        ttk.Button(buttons,text="Close",command=dialog.destroy).pack(side="right")

    def review_correction(self):
        if self.busy: return
        try: ids=parse_ids(self.ids.get())
        except ReviewError as error: self.status.set(str(error));return
        master_path=filedialog.askopenfilename(parent=self.root,title="Choose private master revision",filetypes=[("Quest master","*.nqmaster.json")])
        if not master_path: return
        evidence=filedialog.askopenfilename(parent=self.root,title="Choose complete effective M0 evidence",filetypes=[("Validation logs","*.log *.txt")])
        if not evidence: return
        choice=messagebox.askyesnocancel("Choose review proposal","Yes: review saved title-only drafts. No: propose a static exclusion. Neither changes the addon.",parent=self.root)
        if choice is None: return
        mode="title" if choice else "exclusion"
        reason=simpledialog.askstring("Proposal reason","Enter the reason for this proposed change:",parent=self.root)
        if not reason: return
        def work():
            report=correction_review.prepare(master_path,evidence,ids,mode=mode,reason=reason)
            return master_path,evidence,ids,mode,reason,report
        self.launch(work,correction_preview=True)

    def show_correction(self,value):
        master_path,evidence,ids,mode,reason,report=value
        dialog=tk.Toplevel(self.root);dialog.title("Review existing quest proposal");dialog.geometry("800x580")
        dialog.transient(self.root);dialog.grab_set()
        ttk.Label(dialog,text="Review exact original values and proposed changes. This does not approve or activate any correction.",wraplength=750).pack(padx=12,pady=8)
        frame=ttk.Frame(dialog);frame.pack(fill="both",expand=True,padx=12,pady=8)
        area=tk.Text(frame,wrap="word",font=("Segoe UI",12));scroll=ttk.Scrollbar(frame,command=area.yview)
        area.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");area.pack(fill="both",expand=True)
        lines=[f"Master revision {report['masterRevision']}","Reason: "+reason,""]
        for record in report["records"]:
            operation=record["operation"]
            lines.extend([f"{record['id']} — {record['title']}",f"Expected: {operation['expected']}",f"Proposed: {operation['replacement']}",""])
        lines.extend(["Effective evidence SHA256:",report["evidenceSha256"],"",report["limitations"]])
        area.insert("1.0",chr(10).join(lines));area.configure(state="disabled")
        def confirm():
            path=filedialog.asksaveasfilename(parent=dialog,defaultextension=correction_review.SUFFIX,initialfile="quest-correction.nqcorrection.json",filetypes=[("Private proposal","*.nqcorrection.json")])
            if not path: return
            dialog.destroy()
            def work():
                correction_review.save(path,master_path,evidence,ids,mode=mode,reason=reason,expected=report)
                return "Private correction proposal saved. No generation or installation approval."
            self.launch(work,folder_recovery=True)
        buttons=ttk.Frame(dialog);buttons.pack(fill="x",padx=12,pady=8)
        ttk.Button(buttons,text="Save review proposal only",command=confirm).pack(side="left")
        ttk.Button(buttons,text="Cancel",command=dialog.destroy).pack(side="right")

    def compile_correction(self):
        if self.busy: return
        paths=[]
        for title,pattern in (("Choose saved title proposal","*.nqcorrection.json"),("Choose matching private master","*.nqmaster.json"),("Choose matching M0 validation log","*.log *.txt")):
            path=filedialog.askopenfilename(parent=self.root,title=title,filetypes=[("Required file",pattern)])
            if not path: return
            paths.append(path)
        checkout=filedialog.askdirectory(parent=self.root,title="Choose trusted N-Questie development checkout",mustexist=True)
        if not checkout: return
        import os
        pattern="*.exe" if os.name=="nt" else "*"
        git_path=filedialog.askopenfilename(parent=self.root,title="Choose trusted Git executable",filetypes=[("Executable",pattern)])
        if not git_path: return
        lua_path=filedialog.askopenfilename(parent=self.root,title="Choose trusted Lua 5.1 executable with bit32",filetypes=[("Executable",pattern)])
        if not lua_path: return
        if not messagebox.askyesno("Trusted local tools?", "Only use a trusted development checkout and executables. No live addon or archive code will be executed.",parent=self.root): return
        def work():
            binding=correction_stage.inspect(*paths,checkout,git_path)
            return paths,checkout,git_path,lua_path,binding
        self.launch(work,correction_compile_preview=True)

    def confirm_correction_compile(self,value):
        paths,checkout,git_path,lua_path,binding=value
        dialog=tk.Toplevel(self.root);dialog.title("Confirm isolated title compiler");dialog.geometry("800x580")
        dialog.transient(self.root);dialog.grab_set()
        ttk.Label(dialog,text="Only a private compiler report will be produced. This does not approve changes for installation.",wraplength=750).pack(padx=12,pady=8)
        frame=ttk.Frame(dialog);frame.pack(fill="both",expand=True,padx=12,pady=8)
        area=tk.Text(frame,wrap="word",font=("Segoe UI",12));scroll=ttk.Scrollbar(frame,command=area.yview)
        area.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");area.pack(fill="both",expand=True)
        lines=["Trusted checkout:",binding["checkout"]["revision"],"Saved proposal SHA256:",binding["proposalSha256"],""]
        for record in binding["proposal"]["records"]:
            op=record["operation"];lines.extend([f"Quest {record['id']}",f"Expected: {op['expected']}",f"Proposed: {op['replacement']}",""])
        area.insert("1.0",chr(10).join(lines));area.configure(state="disabled")
        def confirm():
            target=filedialog.asksaveasfilename(parent=dialog,defaultextension=correction_stage.SUFFIX,initialfile="title.nqcorrectioncompile.json",filetypes=[("Private compiler report","*.nqcorrectioncompile.json")])
            if not target: return
            dialog.destroy()
            def work():
                report=correction_stage.save_report(target,*paths,repo=checkout,confirmed_binding=binding,git_exe=git_path,lua_exe=lua_path)
                return f"Isolated title compiler passed: {len(report['changedIds'])} selected titles. No installation approval."
            self.launch(work,folder_recovery=True)
        buttons=ttk.Frame(dialog);buttons.pack(fill="x",padx=12,pady=8)
        ttk.Button(buttons,text="Compile isolated titles only",command=confirm).pack(side="left")
        ttk.Button(buttons,text="Cancel",command=dialog.destroy).pack(side="right")

    def launch(self, operation, folder_recovery=False, master_open=False, approval_preview=False, catalogue_preview=False, correction_preview=False, correction_compile_preview=False, marker_preview=False):
        self.busy = True
        self.edit.configure(state="disabled")
        self.save_drafts_button.configure(state="disabled")
        self.open_drafts_button.configure(state="disabled")
        self.generate_button.configure(state="disabled")
        self.objective_review_button.configure(state="disabled")
        self.correction_review_button.configure(state="disabled")
        self.correction_compile_button.configure(state="disabled")
        self.ordinary_button.configure(state="disabled")
        self.package_button.configure(state="disabled")
        self.verify_package_button.configure(state="disabled")
        self.approval_button.configure(state="disabled")
        self.compiler_button.configure(state="disabled")
        self.guided_button.configure(state="disabled")
        self.reset_compiler_button.configure(state="disabled")
        self.test_bundle_button.configure(state="disabled")
        self.verify_test_button.configure(state="disabled")
        self.recover_test_button.configure(state="disabled")
        self.backup_button.configure(state="disabled")
        self.restore_button.configure(state="disabled")
        self.addon_backup_button.configure(state="disabled")
        self.addon_restore_button.configure(state="disabled")
        self.sv_backup_button.configure(state="disabled")
        self.sv_restore_button.configure(state="disabled")
        self.master_save_button.configure(state="disabled")
        self.master_open_button.configure(state="disabled")
        self.cancel.clear()
        self.run.configure(state="disabled")
        self.direct.configure(state="disabled")
        self.catalogue_button.configure(state="disabled")
        self.stop.configure(state="disabled" if folder_recovery or master_open or approval_preview else "normal")
        self.status.set("Copying offline addon files. Existing records and files remain unchanged." if folder_recovery else "Reading selected records. Previous review remains unchanged until complete.")
        def worker():
            try:
                result = operation()
                self.events.put(("marker_preview" if marker_preview else "correction_compile_preview" if correction_compile_preview else "correction_preview" if correction_preview else "catalogue_preview" if catalogue_preview else "approval_preview" if approval_preview else "master_open" if master_open else "folder_recovery" if folder_recovery else "ok", result))
            except ReviewError as error:
                self.events.put(("error", str(error)))
            except Exception:
                self.events.put(("error", "Offline folder recovery failed." if folder_recovery else "Unable to read export. Check file access and supported HeidiSQL format."))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            kind, value = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            pending, self.pending_profile = self.pending_profile, None
            self.run.configure(state="normal")
            self.direct.configure(state="normal")
            self.catalogue_button.configure(state="normal")
            self.stop.configure(state="disabled")
            if self.cancel.is_set():
                self.status.set("Import cancelled. Previous review retained.")
            elif kind == "error":
                self.status.set(value)
            elif kind == "folder_recovery":
                self.status.set(value)
            elif kind == "marker_preview":
                self.status.set("Review optional marker additions before building the private test bundle.")
                self.confirm_marker_bundle(value)
            elif kind == "correction_compile_preview":
                self.status.set("Exact title proposal and checkout verified; confirm isolated staging.")
                self.confirm_correction_compile(value)
            elif kind == "correction_preview":
                self.status.set("Correction proposal prepared; no runtime change approved.")
                self.show_correction(value)
            elif kind == "catalogue_preview":
                self.status.set("Catalogue comparison complete; previous review and drafts retained.")
                self.show_catalogue(value)
            elif kind == "approval_preview":
                self.status.set("Exact review checked. Inspect the staging-only confirmation.")
                self.confirm_approval(value)
            elif kind == "master_open":
                rows, drafts, revision, self.master_parent = value
                self.records, self.drafts = rows, drafts
                self.tree.delete(*self.tree.get_children())
                for index, row in enumerate(rows):
                    self.tree.insert("", "end", iid=str(index), values=(row["id"], row.get("name", "—"), "Local draft" if drafts.get(row) else row["status"]))
                self.status.set(f"Master revision {revision} opened for local review; no generation approval.")
                self.tree.selection_set("0")
            else:
                self.master_parent = None
                self.drafts.clear()
                self.records = value
                self.tree.delete(*self.tree.get_children())
                for index, row in enumerate(value):
                    self.tree.insert("", "end", iid=str(index),
                                     values=(row["id"], row.get("name", "—"), row["status"]))
                discovered=sum(r.get("chainEvidence",{}).get("seed") is False for r in value)
                status = f"{len(value)} imported records reviewed."
                if discovered:
                    status += f" {discovered} linked quest(s) found automatically."
                status += " Review the records before preparing an update."
                if pending is not None and profiles.verified_review(value):
                    try:
                        profiles.save(pending)
                        status += " Protected connection saved locally."
                    except ReviewError:
                        status += " Review succeeded; protected connection could not be saved."
                elif pending is not None:
                    status += " Connection not saved: no verifiable quest review."
                self.status.set(status)
                if value:
                    self.tree.selection_set("0")
            self.show()
        self.root.after(100, self.poll)

    def save_drafts(self):
        if self.busy or not len(self.drafts):
            return
        if not messagebox.askyesno("Save local drafts?",
                "This file contains private quest text and IDs, not credentials. Keep it local; do not upload it.",
                parent=self.root):
            return
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=draft_file.SUFFIX,
                   filetypes=[("N-Questie drafts", "*.nqdraft.json")],
                   initialfile="quest-edits.nqdraft.json")
        if not path:
            return
        try:
            draft_file.save(path, self.records, self.drafts)
        except ReviewError as error:
            self.status.set(str(error))
            return
        self.status.set(f"{len(self.drafts)} local drafts saved. No source or addon changes.")

    def open_drafts(self):
        if self.busy or not self.records:
            return
        path = filedialog.askopenfilename(parent=self.root,
                                          filetypes=[("N-Questie drafts", "*.nqdraft.json")])
        if not path:
            return
        try:
            restored = draft_file.load(path, self.records)
        except ReviewError as error:
            self.status.set(str(error))
            return
        if len(self.drafts) and not messagebox.askyesno("Replace current drafts?",
                "Replace the current in-memory drafts with the validated file?", parent=self.root):
            return
        self.drafts = restored
        for index, row in enumerate(self.records):
            candidate = None
            if row["status"] == "Review required":
                try:
                    candidate = self.drafts.get(row)
                except ReviewError:
                    pass
            self.tree.set(str(index), "status", "Local draft" if candidate else row["status"])
        self.show()
        self.status.set(f"{len(restored)} local drafts reopened. Source evidence matches; generation is not approved.")

    def review_objectives(self):
        if self.busy or not len(self.drafts):
            return
        path = filedialog.askopenfilename(parent=self.root, title="Choose effective 335 M0 validation log",
                    filetypes=[("Validation logs", "*.log *.txt"), ("All files", "*.*")])
        if not path:
            return
        try:
            report = objective_review.review(self.records, self.drafts, path)
        except ReviewError as error:
            self.status.set(str(error))
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Read-only objective compatibility report")
        dialog.geometry("850x650")
        ttk.Label(dialog, text="Review only: quantities, live ordering and progression are unverified.", wraplength=780).pack(padx=12, pady=8)
        area = ttk.Frame(dialog)
        area.pack(fill="both", expand=True, padx=12, pady=8)
        box = tk.Text(area, wrap="word", font=("Segoe UI", 12))
        scroll = ttk.Scrollbar(area, command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        box.pack(fill="both", expand=True)
        box.insert("1.0", objective_review.format_report(report))
        box.configure(state="disabled")
        ttk.Button(dialog, text="Close", command=dialog.destroy).pack(pady=8)
        self.status.set("Objective comparison complete; no generation approval or data changes.")

    def generate_candidate(self):
        if self.busy or not len(self.drafts):
            return
        try:
            candidate_generator.generate(self.records, self.drafts)
        except ReviewError as error:
            self.status.set(str(error))
            return
        evidence_path = filedialog.askopenfilename(parent=self.root, title="Choose effective 335 M0 validation log",
                            filetypes=[("Validation logs", "*.log *.txt"), ("All files", "*.*")])
        if not evidence_path:
            return
        try:
            from quest_manager_effective_titles import verify_titles
            verify_titles(self.records, self.drafts, evidence_path)
        except ReviewError as error:
            self.status.set(str(error))
            return
        if not messagebox.askyesno("Generate review-only Lua candidate?",
                "Title matches the selected M0 log; its provenance is not authenticated. Review only, not an installable addon.",
                parent=self.root):
            return
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=candidate_generator.SUFFIX,
                   filetypes=[("N-Questie review candidate", "*.nqcandidate.lua")],
                   initialfile="quest-titles.nqcandidate.lua")
        if not path:
            return
        try:
            candidate_generator.save(path, self.records, self.drafts, evidence_path)
        except ReviewError as error:
            self.status.set(str(error))
            return
        self.status.set("Review-only Lua candidate saved with selected M0 evidence hash. No registration or installation.")

    def generate_ordinary(self):
        if self.busy or not self.records or len(self.drafts):
            return
        evidence = filedialog.askopenfilename(parent=self.root, title="Choose effective 335 M0 validation log",
                    filetypes=[("Validation logs","*.log *.txt"),("All files","*.*")])
        if not evidence:
            return
        if not messagebox.askyesno("Generate inactive ordinary quest candidates?",
                "The whole selected batch must be reviewed ordinary source records. This does not approve NPC kill credit, item drops, maps or eligibility. Nothing will be installed. Keep candidates local.", parent=self.root):
            return
        target = filedialog.asksaveasfilename(parent=self.root, defaultextension=ordinary.SUFFIX,
                initialfile="ordinary-quests.nqordinary.lua", filetypes=[("Inactive ordinary candidate","*.nqordinary.lua")])
        if not target:
            return
        def work():
            report = ordinary.save(target,self.records,self.drafts,evidence)
            return f"{len(report['records'])} inactive ordinary candidates saved. Loader/compiler, source and eligibility review still required."
        self.launch(work,folder_recovery=True)

    def build_package(self):
        if self.busy or not self.records or len(self.drafts):
            return
        source = filedialog.askdirectory(parent=self.root, title="Select trusted offline Questie-335 baseline", mustexist=True)
        if not source:
            return
        evidence = filedialog.askopenfilename(parent=self.root,title="Choose effective 335 M0 validation log",filetypes=[("Validation logs","*.log *.txt"),("All files","*.*")])
        if not evidence:
            return
        if not messagebox.askyesno("Build private review archive?",
                "This includes the complete selected addon copy and inactive quest candidates. Keep it private. It is NOT an installable update; no compiler or gameplay approval is implied.",parent=self.root):
            return
        target = filedialog.asksaveasfilename(parent=self.root,defaultextension=review_package.SUFFIX,initialfile="quest-review.nqreview.zip",filetypes=[("Private review archive","*.nqreview.zip")])
        if not target:
            return
        def work():
            result=review_package.build(source,target,self.records,self.drafts,evidence)
            return f"Review ZIP verified: {result['baselineFiles']} unchanged baseline files. Candidate data remains inactive."
        self.launch(work,folder_recovery=True)

    def verify_package(self):
        if self.busy:
            return
        path=filedialog.askopenfilename(parent=self.root,title="Choose offline review ZIP",filetypes=[("Review archive","*.nqreview.zip")])
        if not path:
            return
        def work():
            result=review_package.verify(path)
            return f"Review ZIP integrity verified: {result['files']} files. This is not authenticity or installation approval."
        self.launch(work,folder_recovery=True)

    def inspect_approval(self):
        if self.busy:
            return
        paths=[]
        for title,pattern in (("Choose private master revision","*.nqmaster.json"),
                              ("Choose exact review ZIP","*.nqreview.zip"),
                              ("Choose matching M0 validation log","*.log *.txt")):
            value=filedialog.askopenfilename(parent=self.root,title=title,filetypes=[("Required file",pattern)])
            if not value:
                return
            paths.append(value)
        def work():
            return paths,approval.inspect(*paths)
        self.launch(work,approval_preview=True)

    def confirm_approval(self,value):
        paths,binding=value
        window=tk.Toplevel(self.root)
        window.title("Isolated compiler staging confirmation")
        window.geometry("780x600")
        window.transient(self.root)
        window.grab_set()
        ttk.Label(window,text="Review the exact bound records. This is not permission to install, release or activate the addon.",wraplength=720).pack(padx=12,pady=8)
        body=ttk.Frame(window);body.pack(fill="both",expand=True,padx=12,pady=8)
        area=tk.Text(body,wrap="word",font=("Segoe UI",11))
        scroll=ttk.Scrollbar(body,command=area.yview);area.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");area.pack(fill="both",expand=True)
        lines=[f"Master revision {binding['masterRevision']}", ""]
        lines.extend(f"{r['id']} — {r['title']}" for r in binding["records"])
        lines.extend(["","Exact review ZIP SHA256:",binding["reviewZipSha256"],
                      "Candidate SHA256:",binding["candidateSha256"],
                      "Master SHA256:",binding["masterSha256"],
                      "Selected evidence SHA256:",binding["evidenceSha256"],"",
                      "Compiler, source/marker, progression and native validation remain outstanding.",
                      "Local receipt is not an authenticated signature. Keep private."])
        area.insert("1.0",chr(10).join(lines));area.configure(state="disabled")
        def confirm():
            target=filedialog.asksaveasfilename(parent=window,defaultextension=approval.SUFFIX,
                initialfile="staging.nqapproval.json",filetypes=[("Staging receipt","*.nqapproval.json")])
            if not target:
                return
            window.destroy()
            def work():
                approval.save(target,*paths,confirmed_binding=binding)
                return "Exact local staging receipt saved. Compiler and installation approvals remain pending."
            self.launch(work,folder_recovery=True)
        actions=ttk.Frame(window);actions.pack(fill="x",padx=12,pady=8)
        ttk.Button(actions,text="Confirm isolated staging only",command=confirm).pack(side="left")
        ttk.Button(actions,text="Cancel",command=window.destroy).pack(side="right")

    def reset_guided_setup(self):
        if self.busy:return
        if not messagebox.askyesno("Change compiler setup","Forget the current and saved compiler configuration? No files or tools will be removed.",parent=self.root):return
        if profiles.supported():
            try:toolchain.forget()
            except ReviewError as error:
                self.status.set(str(error));return
        self.guided_settings=None;self.guided_remember=False
        self.status.set("Compiler setup forgotten. Choose trusted tools next time you prepare an update.")

    def start_guided(self):
        if self.busy or not self.records or len(self.drafts): return
        try:
            embedded=bundled.locate()
        except ReviewError as error:
            self.status.set(str(error));return
        if embedded is not None:
            self.start_bundled_guided(embedded);return
        if self.guided_settings is None and profiles.supported():
            try:
                self.guided_settings=toolchain.load()
                self.guided_remember=self.guided_settings is not None
            except ReviewError as error:
                self.status.set(str(error))
                messagebox.showwarning("Saved compiler setup",str(error)+" Use Advanced tools → Forget / change compiler setup to reset it.",parent=self.root)
                return
        settings=self.guided_settings
        remember=self.guided_remember
        if settings is None:
            checkout=filedialog.askdirectory(parent=self.root,title="One-time setup: trusted N-Questie development Git checkout",mustexist=True)
            if not checkout: return
            import os
            pattern="*.exe" if os.name=="nt" else "*"
            paths=[]
            for name,label in (("git","Git"),("lua","Lua 5.1 with bit32")):
                try: selected=compiler_stage.executable(name)
                except ReviewError:
                    selected=filedialog.askopenfilename(parent=self.root,title=f"Select trusted {label} executable",filetypes=[("Executable",pattern)])
                    if not selected: return
                paths.append(selected)
            if not messagebox.askyesno("Trusted compiler setup","Use these trusted local tools and checkout to compile a disposable development copy? No server or live addon writes.",parent=self.root): return
            remember=profiles.supported() and messagebox.askyesno("Remember compiler setup","Remember the verified compiler paths and exact checkout revision on this Windows account after successful preparation? You can change them from Advanced tools.",parent=self.root)
            try:checkout,git_path,lua_path=toolchain.paths(checkout,*paths)
            except ReviewError as error:
                self.status.set(str(error));return
        else:
            try:checkout,git_path,lua_path=toolchain.validate(settings)
            except ReviewError as error:
                self.status.set(str(error));return
        target=filedialog.asksaveasfilename(parent=self.root,defaultextension=test_bundle.SUFFIX,initialfile="N-Questie-update.nqtest.zip",filetypes=[("Private test bundle","*.nqtest.zip")])
        if not target: return
        if not messagebox.askyesno("Prepare test update",f"Analyse and compile the {len(self.records)} imported quests? Technical intermediate files will be managed automatically. Existing, protected or unsupported quests will be listed separately and never silently overwritten. No installation or release approval.",parent=self.root): return
        import copy
        records=copy.deepcopy(self.records)
        def work():
            pinned=toolchain.capture(checkout,git_path,lua_path)
            if settings is not None and pinned!=settings:
                raise ReviewError("Compiler setup or checkout changed. Use Advanced tools to reset and confirm it again.")
            workspace,paths,report=compiler_stage.prepare_guided(records,repo=checkout,git_exe=git_path,lua_exe=lua_path)
            try:
                if toolchain.capture(checkout,git_path,lua_path)!=pinned:
                    raise ReviewError("Compiler setup changed during preparation.")
                if remember and settings is None:
                    try:toolchain.save(pinned)
                    except ReviewError:report["guidedSetupWarning"]="Preparation succeeded, but compiler setup could not be saved."
                report["guidedSetup"]=pinned
                report["guidedRemember"]=remember
                return (paths,checkout,git_path,lua_path,target,report,workspace)
            except BaseException:
                workspace.cleanup();raise
        self.launch(work,folder_recovery=True,marker_preview=True)
        self.status.set("Preparing review, validation and rollback automatically. Private test only.")

    def start_bundled_guided(self,embedded):
        target=filedialog.asksaveasfilename(parent=self.root,defaultextension=test_bundle.SUFFIX,initialfile="N-Questie-update.nqtest.zip",filetypes=[("Private test bundle","*.nqtest.zip")])
        if not target:return
        if not messagebox.askyesno("Prepare test update",f"Analyse {len(self.records)} imported quests using the included compiler and baseline? Existing protected or unsupported quests remain unchanged. No installation or release approval.",parent=self.root):return
        import copy
        records=copy.deepcopy(self.records)
        def work():
            bundled.recheck(embedded)
            workspace,paths,report=compiler_stage.prepare_guided(records,repo=embedded["checkout"],
                lua_exe=embedded["lua"],baseline_sha=embedded["baselineSha256"])
            try:
                bundled.recheck(embedded)
                report["guidedBundled"]=embedded
                return (paths,embedded["checkout"],None,embedded["lua"],target,report,workspace)
            except BaseException:
                workspace.cleanup();raise
        self.launch(work,folder_recovery=True,marker_preview=True)
        self.status.set("Preparing update with included compiler. No separate Git or Lua installation required.")

    def compile_staging(self,test_output=False):
        if self.busy:
            return
        paths=[]
        for title,pattern in (("Choose confirmed staging receipt","*.nqapproval.json"),
                              ("Choose exact private master revision","*.nqmaster.json"),
                              ("Choose exact review ZIP","*.nqreview.zip"),
                              ("Choose matching M0 validation log","*.log *.txt")):
            value=filedialog.askopenfilename(parent=self.root,title=title,filetypes=[("Required file",pattern)])
            if not value: return
            paths.append(value)
        checkout=filedialog.askdirectory(parent=self.root,title="Select trusted N-Questie development Git checkout",mustexist=True)
        if not checkout: return
        import os
        pattern="*.exe" if os.name=="nt" else "*"
        git_path=filedialog.askopenfilename(parent=self.root,title="Select trusted Git executable",filetypes=[("Executable",pattern)])
        if not git_path: return
        lua_path=filedialog.askopenfilename(parent=self.root,title="Select trusted Lua 5.1 executable with bit32",filetypes=[("Executable",pattern)])
        if not lua_path: return
        if not messagebox.askyesno("Run isolated compiler?",
                "Only use tools and source checkout you trust. The compiler runs locally from a disposable copy. It does not execute Lua from the archive, install or release an addon. Compiler validation is not native gameplay approval. Continue?",parent=self.root):
            return
        if test_output:
            if not messagebox.askyesno("Private test bundle only?", "Retain the compiler-validated development addon and exact original rollback reference in a private archive. Do not install or release it. Native gameplay approval is still required.",parent=self.root): return
            target=filedialog.asksaveasfilename(parent=self.root,defaultextension=test_bundle.SUFFIX,initialfile="quest-test.nqtest.zip",filetypes=[("Private test bundle","*.nqtest.zip")])
        else:
            target=filedialog.asksaveasfilename(parent=self.root,defaultextension=compiler_stage.SUFFIX,initialfile="staging.nqcompile.json",filetypes=[("Private compiler report","*.nqcompile.json")])
        if not target: return
        if test_output:
            def work():
                result=compiler_stage.compile_review(*paths,repo=checkout,git_exe=git_path,lua_exe=lua_path)
                return (paths,checkout,git_path,lua_path,target,result)
            self.launch(work,folder_recovery=True,marker_preview=True)
            self.status.set("Compiling reviewed quests and discovering eligible marker proposals. No live writes.")
            return
        def work():
            result=compiler_stage.save_report(target,*paths,repo=checkout,git_exe=git_path,lua_exe=lua_path)
            source_review=result.get("sourceMarkerReview",{})
            unresolved=sum(e["status"].endswith("review required") for r in source_review.get("records",[]) for e in r["entities"])
            summary=f"Isolated compiler passed: {len(result['addedRecords'])} candidates; {result['existingRecords']} existing records preserved."
            if source_review: summary+=f" Source/marker review required for {unresolved} entity observations."
            return summary+" No installation approval."
        self.launch(work,folder_recovery=True)
        self.status.set("Validating exact inputs and compiling disposable baseline and staged data. No live addon writes.")

    def confirm_marker_bundle(self,value):
        paths,checkout,git_path,lua_path,target,report=value[:6]
        workspace=value[6] if len(value)>6 else None
        outcomes=report.get("guidedOutcomes")
        if outcomes is not None:
            self.show_guided_results(value)
            return
        self.confirm_marker_selection(value)

    def show_guided_results(self,value):
        report=value[5];workspace=value[6]
        outcomes=report["guidedOutcomes"]
        if report.get("guidedSetup"):
            self.guided_settings=report["guidedSetup"]
            self.guided_remember=report.get("guidedRemember",False)
        dialog=tk.Toplevel(self.root)
        dialog.title("Imported quest results")
        dialog.geometry("900x620");dialog.minsize(680,460)
        dialog.transient(self.root);dialog.grab_set()
        count=len(report["addedRecords"])
        ttk.Label(dialog,text=f"{len(outcomes)} imported quests • {count} supported additions",
                  font=("Segoe UI",14,"bold")).pack(anchor="w",padx=12,pady=(12,4))
        ttk.Label(dialog,text="Review supported additions and database title corrections together. Other existing quest fields remain unchanged.",wraplength=800).pack(anchor="w",padx=12,pady=(0,8))
        if report.get("guidedSetupWarning"):
            ttk.Label(dialog,text=report["guidedSetupWarning"],wraplength=800).pack(anchor="w",padx=12,pady=4)
        if report.get("guidedBundled"):
            ttk.Label(dialog,text="Included compiler and baseline verified. No external compiler setup required.",wraplength=800).pack(anchor="w",padx=12,pady=4)
        sources=report.get("sourceProvisioning",{})
        counts={k:len(sources.get(k,[])) for k in ("npcs","objects","items")}
        if any(counts.values()):
            ttk.Label(dialog,text=f"New sources: {counts['npcs']} NPCs, {counts['objects']} gameobjects, {counts['items']} items. Static evidence only; native verification pending.",wraplength=800).pack(anchor="w",padx=12,pady=4)
        body=ttk.Frame(dialog);body.pack(fill="both",expand=True,padx=12,pady=4)
        tree=ttk.Treeview(body,columns=("id","name","status"),show="headings",height=8,selectmode="browse")
        for key,label,width in (("id","ID",80),("name","Quest",390),("status","Result",150)):
            tree.heading(key,text=label);tree.column(key,width=width)
        scroll=ttk.Scrollbar(body,command=tree.yview);tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");tree.pack(fill="both",expand=True)
        for i,entry in enumerate(outcomes):
            tree.insert("","end",iid=str(i),values=(entry["id"],entry["title"],entry["status"]))
        detail=ttk.Frame(dialog);detail.pack(fill="both",expand=True,padx=12,pady=4)
        text=tk.Text(detail,wrap="word",height=10,font=("Segoe UI",11),bg="#101923",fg="#f2f5f8")
        bar=ttk.Scrollbar(detail,command=text.yview);text.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");text.pack(fill="both",expand=True)
        def show(_event=None):
            selection=tree.selection()
            if not selection:return
            entry=outcomes[int(selection[0])]
            lines=[entry["reason"]]
            comparison=entry.get("comparison")
            if comparison:
                lines.extend(["",comparison["scope"]])
                for field in comparison["differences"]:
                    lines.extend(["",field["field"],f"  Questie: {field['questie']}",f"  World:   {field['world']}"])
                if not comparison["differences"]:lines.append("No differences observed in the compared fields.")
                if comparison["unavailable"]:lines.extend(["","Unavailable: "+", ".join(comparison["unavailable"])])
                lines.extend(["",comparison["notCompared"]])
            lines.extend(source_review_lines(report.get("sourceMarkerReview",{}),entry["id"]))
            text.configure(state="normal");text.delete("1.0","end");text.insert("1.0",chr(10).join(lines));text.configure(state="disabled")
        tree.bind("<<TreeviewSelect>>",show)
        if outcomes:tree.selection_set("0");show()
        def cancel():
            dialog.destroy()
            if workspace is not None:workspace.cleanup()
            self.status.set("Review closed. No update generated.")
        def proceed(include_titles=False):
            dialog.destroy()
            self.confirm_marker_selection(value,title_review=report.get("guidedTitleReview") if include_titles else None)
        dialog.protocol("WM_DELETE_WINDOW",cancel)
        actions=ttk.Frame(dialog);actions.pack(fill="x",padx=12,pady=10)
        ttk.Button(actions,text=f"Continue with {count} new quests",command=proceed,state="normal" if count else "disabled").pack(side="left")
        title_review=report.get("guidedTitleReview")
        if title_review:
            binding=title_review["binding"]
            corrections=binding["proposal"]["records"]
            def build_titles():
                summary=chr(10).join(f"{r['id']}: {r['operation']['expected']} → {r['operation']['replacement']}" for r in corrections)
                if not messagebox.askyesno("Confirm database title changes",summary+chr(10)*2+
                    "Build a title-only private test package? New quest additions are not included. Established corrections are protected; no installation approval.",parent=dialog):return
                dialog.destroy()
                def work():
                    try:
                        if report.get("guidedSetup"):toolchain.validate(report["guidedSetup"],check_revision=True)
                        extra={}
                        if report.get("guidedBundled"):
                            embedded=report["guidedBundled"];bundled.recheck(embedded)
                            extra["baseline_sha"]=embedded["baselineSha256"]
                        result=correction_stage.compile_titles(*title_review["inputs"],repo=value[1],
                            git_exe=value[2],lua_exe=value[3],confirmed_binding=binding,bundle_target=value[4],**extra)
                        checked=test_bundle.verify(value[4])
                        return f"Private title test package verified: {len(result['changedIds'])} quests, {len(checked['changedFiles'])} changed file. Native testing pending."
                    finally:
                        if workspace is not None:workspace.cleanup()
                self.launch(work,folder_recovery=True)
                self.status.set("Compiling explicitly reviewed database title changes with rollback reference.")
            ttk.Button(actions,text=f"Build {len(corrections)} title changes only",command=build_titles).pack(side="left",padx=8)
            if count:
                ttk.Button(actions,text="Continue with combined update",command=lambda:proceed(True)).pack(side="left",padx=8)
        ttk.Button(actions,text="Cancel" if count or title_review else "Close",command=cancel).pack(side="right")

    def confirm_marker_selection(self,value,title_review=None):
        paths,checkout,git_path,lua_path,target,report=value[:6]
        workspace=value[6] if len(value)>6 else None
        # The compiler will independently recheck the exact receipt and every
        # selected proposal. This UI never grants native or install approval.
        candidates={}; conflicts=set(); blocked=set()
        for record in report.get("sourceMarkerReview",{}).get("records",[]):
            for entity in record.get("entities",[]):
                if entity.get("type") not in ("npc","gameobject"): continue
                key=(entity["type"],entity["id"]);proposal=entity.get("markerProposals")
                if not proposal or not proposal.get("proposedAppend") or proposal.get("unresolved"):
                    blocked.add(key);continue
                if key in candidates and candidates[key]!=proposal: conflicts.add(key)
                candidates[key]=proposal
        for key in blocked|conflicts: candidates.pop(key,None)
        dialog=tk.Toplevel(self.root);dialog.title("Review map markers — private test bundle")
        dialog.geometry("880x650");dialog.minsize(650,480)
        dialog.transient(self.root);dialog.grab_set()
        ttk.Label(dialog,text="Choose optional static marker additions. Nothing is selected automatically. Existing coordinates are retained. Native gameplay and installation are not approved.",wraplength=720).pack(padx=12,pady=8)
        if title_review:
            ttk.Label(dialog,text=f"Combined update includes {len(title_review['binding']['proposal']['records'])} database title changes. Review the exact titles at final confirmation.",wraplength=720).pack(padx=12,pady=4)
        body=ttk.Frame(dialog);body.pack(fill="both",expand=True,padx=12,pady=8)
        tree=ttk.Treeview(body,columns=("kind","id","points"),show="headings",selectmode="extended",height=8)
        for col,label,width in (("kind","Source type",150),("id","Entry ID",100),("points","New points",100)):
            tree.heading(col,text=label);tree.column(col,width=width)
        scroll=ttk.Scrollbar(body,command=tree.yview);tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");tree.pack(fill="both",expand=True)
        keys=sorted(candidates)
        for index,key in enumerate(keys):
            tree.insert("","end",iid=str(index),values=(*key,len(candidates[key]["proposedAppend"])))
        details=tk.Text(dialog,wrap="word",height=10,font=("Segoe UI",11))
        details.pack(fill="both",expand=True,padx=12,pady=4)
        def show_details(_event=None):
            lines=[]
            for iid in tree.selection():
                key=keys[int(iid)]
                lines.append(f"{key[0]} {key[1]}")
                for point in candidates[key]["proposedAppend"]:
                    lines.append(f"  Area {point['areaId']}: {point['percentX']:.3f}%, {point['percentY']:.3f}%")
            details.configure(state="normal");details.delete("1.0","end")
            details.insert("1.0",chr(10).join(lines) or "No marker selected. Build quest-only if no new map points are needed.")
            details.configure(state="disabled")
        tree.bind("<<TreeviewSelect>>",show_details);show_details()
        ttk.Label(dialog,text=f"{len(keys)} reviewable entities. {len(blocked|conflicts)} unavailable or conflicting entities omitted. Unresolved source observations remain in the compiler report.",wraplength=720).pack(padx=12,pady=4)
        actions=ttk.Frame(dialog);actions.pack(fill="x",padx=12,pady=8)
        def cancel_review():
            dialog.destroy()
            if workspace is not None: workspace.cleanup()
        dialog.protocol("WM_DELETE_WINDOW",cancel_review)
        def build_selected():
            selected=[{"kind":keys[int(i)][0],"id":keys[int(i)][1],"proposal":candidates[keys[int(i)]]} for i in tree.selection()]
            if len(selected)>100:
                messagebox.showerror("Selection limit","Choose at most 100 marker entities.",parent=dialog);return
            summary=f"Compile {len(report['addedRecords'])} quests and {len(selected)} explicitly selected marker entities in a disposable checkout?"
            sources=report.get("sourceProvisioning",{})
            for label,key in (("NPC","npcs"),("gameobject","objects"),("item","items")):
                entries=sources.get(key,[])
                if entries:
                    details=[f"{p['id']}: {p['name']} — "+(f"area {p['zoneID']}, {len(p['points'])} static points" if key!="items" else f"{len(p['npcDrops'])} NPC and {len(p['objectDrops'])} gameobject loot owners") for p in entries]
                    summary+=chr(10)*2+f"Include new {label} sources:"+chr(10)+chr(10).join(details)
            if title_review:
                summary+=chr(10)*2+"Include these database title changes:"+chr(10)+chr(10).join(
                    f"{r['id']}: {r['operation']['expected']} → {r['operation']['replacement']}" for r in title_review["binding"]["proposal"]["records"])
            if not messagebox.askyesno("Confirm private test package",summary+chr(10)*2+"No installation or release approval.",parent=dialog): return
            dialog.destroy()
            def work():
                try:
                    if report.get("guidedSetup"):toolchain.validate(report["guidedSetup"],check_revision=True)
                    extra={"title_review":title_review} if title_review else {}
                    if report.get("guidedBundled"):
                        embedded=report["guidedBundled"];bundled.recheck(embedded)
                        extra["baseline_sha"]=embedded["baselineSha256"]
                    result=compiler_stage.compile_review(*paths,repo=checkout,git_exe=git_path,lua_exe=lua_path,
                        bundle_target=target,marker_selection=selected or None,**extra)
                    checked=test_bundle.verify(target)
                    titles=len(result.get("titleStaging",{}).get("changedIds",[]))
                    return f"Private test bundle verified: {len(result['addedRecords'])} new quests, {titles} title corrections, {len(selected)} marker entities, {len(checked['changedFiles'])} changed files. Native testing pending."
                finally:
                    if workspace is not None: workspace.cleanup()
            self.launch(work,folder_recovery=True)
            self.status.set("Rechecking exact inputs and selected markers; building private test and rollback copies.")
        ttk.Button(actions,text="Build test package",command=build_selected).pack(side="left")
        ttk.Button(actions,text="Cancel",command=cancel_review).pack(side="right")

    def verify_test_bundle(self):
        if self.busy: return
        path=filedialog.askopenfilename(parent=self.root,title="Choose private test bundle",filetypes=[("Test bundle","*.nqtest.zip")])
        if not path: return
        def work():
            result=test_bundle.verify(path)
            return f"Test bundle integrity verified: {result['runtimeFiles']} files per copy, {len(result['changedFiles'])} intended changed file(s). Native testing and installation approval remain pending."
        self.launch(work,folder_recovery=True)

    def recover_test_bundle(self):
        if self.busy: return
        path=filedialog.askopenfilename(parent=self.root,title="Choose trusted private test bundle",filetypes=[("Test bundle","*.nqtest.zip")])
        if not path: return
        choice=messagebox.askyesnocancel("Which offline copy?",
                "Yes: recover the original rollback reference. No: recover the staged development test copy. Neither may be installed without approval.",parent=self.root)
        if choice is None: return
        parent=filedialog.askdirectory(parent=self.root,title="Choose existing offline recovery parent",mustexist=True)
        if not parent: return
        from pathlib import Path
        name=simpledialog.askstring("New recovery folder","Enter a new folder name:",initialvalue="Questie-rollback-reference" if choice else "Questie-development-test",parent=self.root)
        if not name: return
        try:
            addon_backup.relative_name(name)
            if "/" in name: raise ReviewError("Use one new folder name.")
        except ReviewError as error:
            self.status.set(str(error));return
        target=Path(parent)/name
        if not messagebox.askyesno("Recover verified offline copy?",
                "A new folder will be created. No existing files will be replaced. The archive is not an authenticated signature. Do not install or release this copy.",parent=self.root): return
        def work():
            result=test_bundle.recover(path,target,staged=not choice)
            return f"Recovered {result['runtimeFiles']} verified files into a new offline folder. Installation not approved."
        self.launch(work,folder_recovery=True)

    def backup_file(self):
        if self.busy:
            return
        source = filedialog.askopenfilename(parent=self.root, title="Choose saved draft or candidate",
                     filetypes=[("Quest Manager files", "*.nqdraft.json *.nqcandidate.lua")])
        if not source:
            return
        if not messagebox.askyesno("Create recovery copy?",
                "This backup is not encrypted and may contain private quest text. Keep it local.", parent=self.root):
            return
        destination = filedialog.asksaveasfilename(parent=self.root, defaultextension=recovery.SUFFIX,
                          filetypes=[("Quest Manager backup", "*.nqbackup.json")],
                          initialfile="quest-recovery.nqbackup.json")
        if not destination:
            return
        try:
            recovery.backup(source, destination)
        except ReviewError as error:
            self.status.set(str(error))
            return
        self.status.set("Recovery copy saved with SHA256 integrity check. Original file unchanged.")

    def restore_file(self):
        if self.busy:
            return
        source = filedialog.askopenfilename(parent=self.root, title="Choose backup",
                     filetypes=[("Quest Manager backup", "*.nqbackup.json")])
        if not source:
            return
        try:
            kind, _ = recovery.inspect(source)
        except ReviewError as error:
            self.status.set(str(error))
            return
        if not messagebox.askyesno("Recover to a new file?",
                "Integrity checked, not authenticated. Nothing will be opened or installed. Existing files cannot be replaced.",
                parent=self.root):
            return
        suffix = recovery.KINDS[kind]
        destination = filedialog.asksaveasfilename(parent=self.root, defaultextension=suffix,
                          filetypes=[("Recovered manager file", "*"+suffix)],
                          initialfile="recovered"+suffix)
        if not destination:
            return
        try:
            recovery.restore(source, destination)
        except ReviewError as error:
            self.status.set(str(error))
            return
        self.status.set("File recovered. Reopen drafts against matching source; candidates remain review-only.")

    def addon_folder_operation(self, restoring, savedvariables=False):
        if self.busy:
            return
        title = "Choose backup folder" if restoring else ("Choose account or character SavedVariables folder" if savedvariables else "Choose offline Questie-335 addon folder")
        source = filedialog.askdirectory(parent=self.root, title=title, mustexist=True)
        if not source:
            return
        parent = filedialog.askdirectory(parent=self.root, title="Choose offline destination parent (outside AddOns and WTF)", mustexist=True)
        if not parent:
            return
        name = simpledialog.askstring("New folder name", "Enter a new folder name:", parent=self.root)
        if not name:
            return
        try:
            if len(addon_backup.relative_name(name).parts) != 1:
                raise ReviewError("Enter one folder name, not a path.")
        except ReviewError as error:
            self.status.set(str(error))
            return
        from pathlib import Path
        target = Path(parent) / name
        if not messagebox.askyesno("Offline folder copy?",
                "Close WoW first. Use only a trusted local source. Copies may contain private custom data; no existing folder is replaced and nothing is installed.", parent=self.root):
            return
        def work():
            operation = addon_backup.restore if restoring else addon_backup.create
            count = operation(source, target, savedvariables=savedvariables)
            return f"Offline folder copy completed: {count} files. No addon installation or existing file replacement."
        self.launch(work, folder_recovery=True)

    def backup_addon(self):
        self.addon_folder_operation(False)

    def restore_addon(self):
        self.addon_folder_operation(True)

    def backup_sv(self):
        self.addon_folder_operation(False, savedvariables=True)

    def restore_sv(self):
        self.addon_folder_operation(True, savedvariables=True)

    def save_master(self):
        if self.busy or not self.records:
            return
        previous = None
        choice = messagebox.askyesnocancel("Private master revision",
                  "Extend an existing master revision? To revise existing proposals, first open their exact parent revision. Choose No for a new register.", parent=self.root)
        if choice is None:
            return
        if choice:
            previous = filedialog.askopenfilename(parent=self.root, title="Choose previous master revision", filetypes=[("Private master", "*.nqmaster.json")])
            if not previous:
                return
        target = filedialog.asksaveasfilename(parent=self.root, defaultextension=master.SUFFIX,
                  initialfile="quest-master.nqmaster.json", filetypes=[("Private master", "*.nqmaster.json")])
        if not target:
            return
        count = sum(r["status"] == "Review required" for r in self.records)
        expected_parent = self.master_parent if previous else None
        if not messagebox.askyesno("Save pending master review?",
                f"Review scope: {count} records. Private source data and proposed edits only. Existing proposals can change only from their exact opened revision. No approval or installation. Store outside WoW and GitHub.", parent=self.root):
            return
        def work():
            doc = master.save(target, self.records, self.drafts, previous, expected_parent=expected_parent)
            return f"Private master revision {doc['revision']} saved: {len(doc['records'])} records. Prior revision preserved; no generation approval."
        self.launch(work, folder_recovery=True)

    def open_master(self):
        if self.busy:
            return
        try:
            ids = parse_ids(self.ids.get())
        except ReviewError as error:
            self.status.set(str(error))
            return
        path = filedialog.askopenfilename(parent=self.root, title="Choose private master revision", filetypes=[("Private master", "*.nqmaster.json")])
        if not path or not self.confirm_replace():
            return
        self.launch(lambda: master.select_with_revision(path, ids), master_open=True)

    def confirm_replace(self, parent=None):
        return not len(self.drafts) or messagebox.askyesno(
            "Replace current review?", "A successful new import clears current in-memory drafts. Save them to a local file first if needed.",
            parent=parent or self.root)

    def close(self):
        if self.busy:
            self.status.set("An operation is active. Cancel an import or let an offline copy finish before closing.")
            return
        if not len(self.drafts) or messagebox.askyesno(
                "Close Quest Manager?", "Current in-memory drafts will be discarded. Previously saved files remain.", parent=self.root):
            self.root.destroy()

    def edit_selected(self):
        selected = self.tree.selection()
        if self.busy or not selected:
            return
        record = self.records[int(selected[0])]
        try:
            initial = original(record)
            existing = self.drafts.get(record)
        except ReviewError as error:
            self.status.set(str(error))
            return
        fields = existing["fields"] if existing else initial
        dialog = tk.Toplevel(self.root)
        dialog.title("Local quest draft")
        dialog.geometry("860x680")
        dialog.minsize(700, 600)
        dialog.transient(self.root)
        dialog.grab_set()
        panel = ttk.Frame(dialog, padding=14)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=f"Quest {record['id']} - local candidate only",
                  font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tabs = ttk.Notebook(panel)
        tabs.pack(fill="both", expand=True, pady=8)
        text_tab = ttk.Frame(tabs, padding=10)
        objectives_tab = ttk.Frame(tabs, padding=10)
        tabs.add(text_tab, text="Quest text")
        tabs.add(objectives_tab, text="Objective slots")
        ttk.Label(text_tab, text="Quest title").pack(anchor="w", pady=(12, 2))
        name = ttk.Entry(text_tab)
        name.insert(0, fields["LogTitle"])
        name.pack(fill="x", pady=(0, 10))
        ttk.Label(text_tab, text="Quest log description").pack(anchor="w")
        description = tk.Text(text_tab, wrap="word", height=8, font=("Segoe UI", 12), bg="#101923", fg="#f2f5f8", insertbackground="#ffffff")
        description.insert("1.0", fields["LogDescription"])
        description.pack(fill="both", expand=True)
        entries = {}
        for col, label in enumerate(("Objective", "Entry ID", "Required count")):
            ttk.Label(objectives_tab, text=label).grid(row=0, column=col, padx=6, sticky="w")
        for i, (kind, entry, count) in enumerate(SLOTS, 1):
            label = ("NPC / object " if kind == "entity" else "Item ") + entry[-1]
            ttk.Label(objectives_tab, text=label).grid(row=i, column=0, padx=6, sticky="w")
            for col, key in ((1, entry), (2, count)):
                widget = ttk.Entry(objectives_tab, width=15)
                widget.insert(0, str(fields[key]))
                widget.grid(row=i, column=col, padx=6, pady=2)
                entries[key] = widget
        ttk.Label(objectives_tab, text="Negative entity ID = gameobject; positive = NPC credit. 0 / 0 = unused. Changing objectives requires new evidence.",
                  wraplength=650).grid(row=len(SLOTS)+1, column=0, columnspan=3, sticky="w", pady=8)
        message = tk.StringVar(value="Original imported data remains unchanged. Relationships and progression are read-only. Objective edits require revalidation.")
        ttk.Label(panel, textvariable=message, wraplength=600).pack(anchor="w", pady=8)
        actions = ttk.Frame(panel)
        actions.pack(fill="x")
        def save_candidate():
            values = {"LogTitle": name.get(), "LogDescription": description.get("1.0", "end-1c")}
            values.update({key: widget.get() for key, widget in entries.items()})
            try:
                candidate = draft(record, values)
            except ReviewError as error:
                message.set(str(error))
                return
            if candidate and not messagebox.askyesno(
                    "Keep local draft?", f"{len(candidate['changes'])} changed fields. No addon or server changes.",
                    parent=dialog):
                return
            self.drafts.put(record, values)
            dialog.destroy()
            self.show()
            self.status.set("Local draft kept in memory." if candidate else "No changes; local draft cleared.")
        def discard():
            if messagebox.askyesno("Discard draft?", "Remove the local draft and keep imported values?", parent=dialog):
                self.drafts.discard(record)
                dialog.destroy()
                self.show()
        ttk.Button(actions, text="Keep local draft", command=save_candidate).pack(side="left")
        ttk.Button(actions, text="Discard draft", command=discard).pack(side="left", padx=8)
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right")

    def show(self, _event=None):
        selected = self.tree.selection()
        row = self.records[int(selected[0])] if selected else None
        editable = row is not None and row["status"] == "Review required"
        candidate = None
        if editable:
            try:
                candidate = self.drafts.get(row)
            except ReviewError:
                editable = False
        self.edit.configure(state="normal" if editable and not self.busy else "disabled")
        self.save_drafts_button.configure(state="normal" if len(self.drafts) and not self.busy else "disabled")
        self.open_drafts_button.configure(state="normal" if self.records and not self.busy else "disabled")
        self.generate_button.configure(state="normal" if len(self.drafts) and not self.busy else "disabled")
        self.objective_review_button.configure(state="normal" if len(self.drafts) and not self.busy else "disabled")
        self.correction_review_button.configure(state="disabled" if self.busy else "normal")
        self.correction_compile_button.configure(state="disabled" if self.busy else "normal")
        self.ordinary_button.configure(state="normal" if self.records and not self.busy and not len(self.drafts) else "disabled")
        self.package_button.configure(state="normal" if self.records and not self.busy and not len(self.drafts) else "disabled")
        self.verify_package_button.configure(state="disabled" if self.busy else "normal")
        self.approval_button.configure(state="disabled" if self.busy else "normal")
        self.compiler_button.configure(state="disabled" if self.busy else "normal")
        self.guided_button.configure(state="normal" if self.records and not self.busy and not len(self.drafts) else "disabled")
        self.reset_compiler_button.configure(state="disabled" if self.busy else "normal")
        self.test_bundle_button.configure(state="disabled" if self.busy else "normal")
        self.verify_test_button.configure(state="disabled" if self.busy else "normal")
        self.recover_test_button.configure(state="disabled" if self.busy else "normal")
        self.backup_button.configure(state="disabled" if self.busy else "normal")
        self.restore_button.configure(state="disabled" if self.busy else "normal")
        self.addon_backup_button.configure(state="disabled" if self.busy else "normal")
        self.addon_restore_button.configure(state="disabled" if self.busy else "normal")
        self.sv_backup_button.configure(state="disabled" if self.busy else "normal")
        self.sv_restore_button.configure(state="disabled" if self.busy else "normal")
        self.master_save_button.configure(state="normal" if not self.busy and any(r["status"] == "Review required" for r in self.records) else "disabled")
        self.master_open_button.configure(state="disabled" if self.busy else "normal")
        if selected:
            self.tree.set(selected[0], "status", "Local draft" if candidate else row["status"])
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        if row is not None:
            display = {"localDraft": candidate, "originalReview": row} if candidate else row
            if self.raw_details.get():
                self.details.insert("1.0", json.dumps(display, ensure_ascii=False, indent=2))
            else:
                source=row.get("source",{}); fields=candidate["fields"] if candidate else source
                lines=[f"Quest {row['id']} — {fields.get('LogTitle',row.get('name','No title available'))}",
                       "Status: "+("Local draft — not applied" if candidate else row["status"])]
                if source:
                    lines.extend([f"Required level: {source.get('MinLevel','Unknown')}   Quest level: {source.get('QuestLevel','Unknown')}",
                                  "",fields.get("LogDescription",""),"","Objectives:"])
                    objectives=candidate["proposedObjectives"] if candidate else row.get("objectives",[])
                    for obj in objectives:
                        lines.append(f"  {obj['type']} {obj['id']} × {obj['count']}")
                    if not objectives: lines.append("  None observed.")
                    for label,direction in (("Starts with","starts"),("Ends with","ends")):
                        links=row.get("relationships",{}).get(direction,[])
                        lines.append(label+": "+(", ".join(f"{x['type']} {x['id']}" for x in links) or "Not established"))
                if row.get("issues"):
                    lines.extend(["","Review notes:",*["• "+issue for issue in row["issues"]]])
                self.details.insert("1.0",chr(10).join(lines))
        self.details.configure(state="disabled")

def main():
    import sys
    if sys.argv[1:] == ["--portable-smoke-test"]:
        from quest_manager_portable_smoke import exercise
        return exercise()
    if sys.argv[1:] == ["--smoke-test"]:
        # Isolated packaging check: no saved profiles, DB, or addon access.
        import pymysql
        import ssl
        root = tk.Tk()
        try:
            root.withdraw()
            app = App(root)
            root.update_idletasks()
            assert app.tree is not None and not app.busy and not app.records
            assert profiles.supported()
            assert ssl.create_default_context() is not None
            from quest_manager_gui_smoke import exercise
            exercise(app)
        finally:
            root.destroy()
        return 0
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
