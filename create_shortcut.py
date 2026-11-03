import os
from pathlib import Path
import subprocess
import sys

user_home = Path.home()
desktop_locations = [
    user_home / "Desktop",
    user_home / "OneDrive" / "Bureau",
    user_home / "OneDrive" / "Desktop",
]

base_dir = Path(__file__).resolve().parent
pythonw_bin = base_dir / ".venv" / "Scripts" / "pythonw.exe"
main_py = base_dir / "main.py"
target = str(pythonw_bin)
args = str(main_py)
cwd = str(base_dir)
icon = r"C:\Windows\System32\imageres.dll,147"

created = []

# Try win32com first, fallback to powershell WScript
wscript = None
try:
    import win32com.client
    wscript = win32com.client.Dispatch("WScript.Shell")
except Exception:
    wscript = None

for loc in set(desktop_locations):
    if loc.exists():
        lnk_path = loc / "Pierre's Power Scraper.lnk"
        if wscript:
            shortcut = wscript.CreateShortcut(str(lnk_path))
            shortcut.TargetPath = target
            shortcut.Arguments = f'"{args}"'
            shortcut.WorkingDirectory = cwd
            shortcut.Description = "Pierre's Power Scraper — Unified Grid Dashboard"
            shortcut.IconLocation = icon
            shortcut.Save()
            created.append(str(lnk_path))
        else:
            ps_script = (
                f'$sh = New-Object -ComObject WScript.Shell; '
                f'$s = $sh.CreateShortcut("{str(lnk_path)}"); '
                f'$s.TargetPath = "{target}"; '
                f'$s.Arguments = \'"{args}"\'; '
                f'$s.WorkingDirectory = "{cwd}"; '
                f'$s.Description = "Pierre\'s Power Scraper — Unified Grid Dashboard"; '
                f'$s.IconLocation = "{icon}"; '
                f'$s.Save();'
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True)
            created.append(str(lnk_path))

print("Created shortcuts:", created)
