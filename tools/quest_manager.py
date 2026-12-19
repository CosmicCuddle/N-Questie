"""NAXX Quest Manager — first working offline review slice."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from quest_manager_review import parse_ids, read_snapshot, preview, ReviewError
from quest_manager_db import ConnectionInput, read_world
from quest_manager_coordinates import attach as attach_map_evidence
import quest_manager_profiles as profiles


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
        self.pending_profile = None
        self.path = tk.StringVar()
        self.ids = tk.StringVar()
        self.status = tk.StringVar(value="Select a local HeidiSQL world export.")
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
        ttk.Label(panel, text="Import quests • Offline review", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(panel, text="Read-only preview. No addon, master or server changes.").pack(anchor="w", pady=(2, 12))
        file_row = ttk.Frame(panel)
        file_row.pack(fill="x")
        ttk.Entry(file_row, textvariable=self.path).pack(side="left", fill="x", expand=True)
        ttk.Button(file_row, text="Choose export", command=self.choose).pack(side="left", padx=(8, 0))
        ttk.Label(panel, text="Quest IDs or ranges (paste up to 100)").pack(anchor="w", pady=(12, 2))
        ttk.Entry(panel, textvariable=self.ids).pack(fill="x")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=10)
        self.run = ttk.Button(buttons, text="Review selected quests", command=self.start)
        self.run.pack(side="left")
        self.direct = ttk.Button(buttons, text="Read database", command=self.start_direct)
        self.direct.pack(side="left", padx=(8, 0))
        self.stop = ttk.Button(buttons, text="Cancel", command=self.cancel.set, state="disabled")
        self.stop.pack(side="left", padx=8)
        ttk.Label(panel, textvariable=self.status, wraplength=950).pack(anchor="w")
        panes = ttk.Panedwindow(panel, orient="vertical")
        panes.pack(fill="both", expand=True, pady=(8, 0))
        listing = ttk.Frame(panes)
        panes.add(listing, weight=1)
        self.tree = ttk.Treeview(listing, columns=("id", "name", "status"), show="headings", height=6)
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
        self.details = tk.Text(detail, wrap="word", bg="#101923", fg="#f2f5f8",
                               font=("Segoe UI", 12), padx=10, pady=10, state="disabled")
        scroll = ttk.Scrollbar(detail, command=self.details.yview)
        self.details.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.details.pack(fill="both", expand=True)
        root.after(100, self.poll)

    def choose(self):
        chosen = filedialog.askopenfilename(filetypes=[("World exports", "*.sql *.zip"), ("All files", "*.*")])
        if chosen:
            self.path.set(chosen)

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
        self.launch(lambda: preview(ids, *read_snapshot(path, ids, self.cancel.is_set)))

    def start_direct(self):
        if self.busy:
            return
        try:
            ids = parse_ids(self.ids.get())
        except ReviewError as error:
            self.status.set(str(error))
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Read-only world connection")
        dialog.transient(self.root)
        dialog.grab_set()
        values = {}
        for row, (key, label, default) in enumerate((
            ("host", "Certificate-matching host", ""), ("port", "Port", "3306"),
            ("database", "World database", ""), ("user", "Dedicated SELECT-only user", ""),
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
        ttk.Label(dialog, textvariable=message, wraplength=520).grid(row=9, column=0, columnspan=3, padx=12, pady=8)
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
            self.pending_profile = profile if remember.get() and profiles.supported() else None
            loaded[0] = None
            values["password"].delete(0, "end")
            dbc_path = dbc.get().strip()
            dialog.destroy()
            def operation():
                records = read_world(profile, ids, self.cancel.is_set)
                if dbc_path:
                    attach_map_evidence(records, dbc_path, self.cancel.is_set)
                return records
            self.launch(operation)
        ttk.Button(dialog, text="Verify access and review", command=submit).grid(row=10, column=1, pady=12)
        ttk.Button(dialog, text="Cancel", command=dialog.destroy).grid(row=10, column=0, pady=12)

    def launch(self, operation):
        self.busy = True
        self.cancel.clear()
        self.run.configure(state="disabled")
        self.direct.configure(state="disabled")
        self.stop.configure(state="normal")
        self.status.set("Reading selected records. Previous review remains unchanged until complete.")
        def worker():
            try:
                result = operation()
                self.events.put(("ok", result))
            except ReviewError as error:
                self.events.put(("error", str(error)))
            except Exception:
                self.events.put(("error", "Unable to read export. Check file access and supported HeidiSQL format."))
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
            self.stop.configure(state="disabled")
            if self.cancel.is_set():
                self.status.set("Import cancelled. Previous review retained.")
            elif kind == "error":
                self.status.set(value)
            else:
                self.records = value
                self.tree.delete(*self.tree.get_children())
                for index, row in enumerate(value):
                    self.tree.insert("", "end", iid=str(index),
                                     values=(row["id"], row.get("name", "—"), row["status"]))
                status = f"{len(value)} selected records reviewed. Generation is not available in this slice."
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

    def show(self, _event=None):
        selected = self.tree.selection()
        if selected:
            row = self.records[int(selected[0])]
            self.details.configure(state="normal")
            self.details.delete("1.0", "end")
            self.details.insert("1.0", json.dumps(row, ensure_ascii=False, indent=2))
            self.details.configure(state="disabled")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
