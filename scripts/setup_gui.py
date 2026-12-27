"""Choose an installation location before starting any setup operation."""
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

def main():
    root = tk.Tk()
    root.title("ICT-SMC Brain setup")
    location = tk.StringVar(value=str(Path(__file__).resolve().parents[1]))
    tk.Label(root, text="Select installation drive or folder").pack(padx=20, pady=8)
    tk.Entry(root, textvariable=location, width=58).pack(padx=20)
    def browse():
        selected = filedialog.askdirectory(parent=root, initialdir=location.get(), mustexist=True)
        if selected:
            location.set(selected)
    tk.Button(root, text="Browse drives / folders", command=browse).pack(pady=8)
    tk.Label(root, text="An isolated .ict-smc-env folder will be created inside your selection.").pack(padx=20)
    def action(name):
        try:
            parent = Path(location.get()).expanduser().resolve(strict=True)
            if not parent.is_dir():
                raise ValueError("Select an existing folder")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Invalid location", str(exc), parent=root)
            return
        target = parent / ".ict-smc-env"
        if name in ("install", "uninstall"):
            prompt = ("Install or repair the isolated environment at" if name == "install" else "Remove only the owned environment at")
            if not messagebox.askyesno("Confirm setup", f"{prompt}:\n{target}\n\nContinue?", parent=root):
                return
        try:
            subprocess.Popen([sys.executable, str(Path(__file__).with_name("install_environment.py")), name, "--install-dir", str(parent)])
        except OSError as exc:
            messagebox.showerror("Setup error", str(exc), parent=root)
    for label, name in [("Install / Repair", "install"), ("Launch broker manager", "launch"), ("Uninstall environment", "uninstall")]:
        tk.Button(root, text=label, width=32, command=lambda n=name: action(n)).pack(padx=20,pady=8)
    tk.Button(root, text="Cancel / Close setup", width=32, command=root.destroy).pack(pady=8)
    root.mainloop()

if __name__ == "__main__":
    main()
