"""Responsive setup UI with cooperative cancellation."""
import json
import queue
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from release_installer import preferences, hardware

def main():
    root = tk.Tk()
    root.title("ICT-SMC Brain setup")
    saved = preferences()
    default = str(Path(__file__).resolve().parents[1])
    fields = {}
    for key, label in [("parent", "Application installation folder"), ("data", "Dataset folder"), ("models", "Model folder")]:
        tk.Label(root, text=label).pack()
        var = tk.StringVar(value=saved.get(key, default))
        fields[key] = var
        tk.Entry(root, textvariable=var, width=65).pack()
        def browse(v=var):
            chosen = filedialog.askdirectory(parent=root, mustexist=True)
            if chosen:
                v.set(chosen)
        tk.Button(root, text="Browse", command=browse).pack()
    history = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="Collect historical MT5 data (major FX and gold; optional)", variable=history).pack()
    status = tk.StringVar(value="Ready")
    bar = ttk.Progressbar(root, maximum=100, length=420)
    bar.pack(pady=8)
    tk.Label(root, textvariable=status, wraplength=480).pack()
    events = queue.Queue()
    active = None
    token = None
    launch_error = None
    def worker(args):
        try:
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as p:
                for line in p.stdout:
                    events.put(("line", line.strip()))
                events.put(("done", p.wait()))
        except OSError as exc:
            events.put(("line", str(exc)))
            events.put(("done", 1))
    def start(action):
        nonlocal active, token, launch_error
        if active:
            return
        if action == "install" and not messagebox.askyesno("Confirm", "Install a validated release under " + fields["parent"].get() + "?"):
            return
        launch_error = None
        token = Path(tempfile.mkdtemp(prefix="ict-setup-")) / "cancel"
        args = [sys.executable, "-u", str(Path(__file__).with_name("release_installer.py")), action, "--parent", fields["parent"].get(), "--data", fields["data"].get(), "--models", fields["models"].get(), "--cancel-token", str(token)]
        if action == "install" and history.get():
            args.append("--historical-data")
        finish_button.config(state="disabled")
        active = action
        bar["value"] = 0
        threading.Thread(target=worker, args=(args,), daemon=True).start()
    def cancel():
        if active == "install":
            token.touch()
            status.set("Cancellation requested; waiting for cleanup")
        elif active:
            messagebox.showinfo("Running", "Close the broker manager before closing setup.")
        else:
            root.destroy()
    def finish():
        if not active:
            root.destroy()
    def poll():
        nonlocal active, launch_error
        while not events.empty():
            kind, value = events.get()
            if kind == "done":
                completed_action = active
                active = None
                status.set("Completed" if value == 0 else "Cancelled or failed; see preceding output")
                if value != 0 and completed_action == "launch" and launch_error:
                    status.set(launch_error)
                    messagebox.showerror("Application launch blocked", launch_error)
                if token:
                    token.unlink(missing_ok=True)
                    token.parent.rmdir()
                if value == 0 and completed_action == "install":
                    bar["value"] = 100
                    status.set("Installation validated. Click Finish Install to close setup, or Launch Application.")
                    finish_button.config(state="normal")
                elif value == 0 and completed_action == "launch":
                    root.destroy()
                    return
            elif value.startswith("LAUNCH_ERROR "):
                launch_error = value.removeprefix("LAUNCH_ERROR ")
                status.set(launch_error)
                print(value, flush=True)
            elif value.startswith("PROGRESS "):
                _, pct, msg = value.split(" ", 2)
                bar["value"] = int(pct)
                status.set(msg)
            else:
                print(value, flush=True)
                status.set(value[-250:])
        root.after(100, poll)
    tk.Button(root, text="Detect hardware", command=lambda: messagebox.showinfo("Hardware", json.dumps(hardware(), indent=2))).pack()
    tk.Button(root, text="Install / Repair", command=lambda: start("install")).pack()
    tk.Button(root, text="Launch Application", command=lambda: start("launch")).pack()
    finish_button = tk.Button(root, text="Finish Install", command=finish, state="disabled")
    finish_button.pack()
    tk.Button(root, text="Cancel / Close", command=cancel).pack()
    root.protocol("WM_DELETE_WINDOW", cancel)
    root.after(100, poll)
    root.mainloop()

if __name__ == "__main__":
    main()
