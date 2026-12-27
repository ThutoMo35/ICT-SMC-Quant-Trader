"""Local installer controls; never launches live trading."""
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

def action(name):
    if name == "uninstall" and not messagebox.askyesno("Uninstall", "Remove the isolated application environment? Source and user data will be preserved."):
        return
    subprocess.Popen([sys.executable, str(Path(__file__).with_name("install_environment.py")), name])

root = tk.Tk()
root.title("ICT-SMC Brain setup")
for label, name in [("Install / Repair", "install"), ("Launch broker manager", "launch"), ("Uninstall environment", "uninstall")]:
    tk.Button(root, text=label, width=32, command=lambda n=name: action(n)).pack(padx=20,pady=8)
root.mainloop()
