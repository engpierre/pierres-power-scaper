#!/usr/bin/env python3
"""
create_publish_shortcut.py
==========================
Creates a 1-click desktop shortcut:
'Pierre's Power Scraper - Publish to Cloud.lnk'
pointing to C:\\Anti-Gravity-Core\\pierres_power_scraper\\publish_to_cloudflare.bat
"""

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
bat_path = base_dir / "publish_to_cloudflare.bat"
target = str(bat_path)
cwd = str(base_dir)
shortcut_name = "Pierre's Power Scraper - Publish to Cloud.lnk"
description = "Pierre's Power Scraper — One-Click Publish to Cloudflare Pages (24/7 Edge)"
icon = r"C:\Windows\System32\shell32.dll,14"  # Globe / Web icon

created = []

wscript = None
try:
    import win32com.client
    wscript = win32com.client.Dispatch("WScript.Shell")
except Exception:
    wscript = None

for loc in set(desktop_locations):
    if loc.exists():
        lnk_path = loc / shortcut_name
        try:
            if wscript:
                shortcut = wscript.CreateShortcut(str(lnk_path))
                shortcut.TargetPath = target
                shortcut.WorkingDirectory = cwd
                shortcut.Description = description
                shortcut.IconLocation = icon
                shortcut.Save()
                created.append(str(lnk_path))
            else:
                ps_script = (
                    f'$sh = New-Object -ComObject WScript.Shell; '
                    f'$s = $sh.CreateShortcut("{str(lnk_path)}"); '
                    f'$s.TargetPath = "{target}"; '
                    f'$s.WorkingDirectory = "{cwd}"; '
                    f'$s.Description = "{description}"; '
                    f'$s.IconLocation = "{icon}"; '
                    f'$s.Save();'
                )
                subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, check=True)
                created.append(str(lnk_path))
        except Exception as e:
            print(f"[WARN] Could not create shortcut in {loc}: {e}", file=sys.stderr)

print("[SUCCESS] Created desktop shortcuts:")
for p in created:
    print(f"  • {p}")
