import os
from pathlib import Path
import subprocess

user_home = Path.home()
desktop_locations = [
    user_home / "Desktop",
    user_home / "OneDrive" / "Bureau",
    user_home / "OneDrive" / "Desktop",
]

base_dir = Path(__file__).resolve().parent
target = str(base_dir / "start_cloudflare_scraper.bat")
cwd = str(base_dir)
icon = r"C:\Windows\System32\shell32.dll,14"  # World globe / network icon

created = []

for loc in set(desktop_locations):
    if loc.exists():
        lnk_path = loc / "Pierre's Power Scraper (Cloudflare Live).lnk"
        vbs_content = (
            'Set sh = CreateObject("WScript.Shell")\n'
            f'Set s = sh.CreateShortcut("{str(lnk_path)}")\n'
            f's.TargetPath = "{target}"\n'
            f's.WorkingDirectory = "{cwd}"\n'
            's.Description = "Pierre\'s Power Scraper — Cloudflare Live Tunnel (pierrepowerscraper.ca)"\n'
            f's.IconLocation = "{icon}"\n'
            's.Save\n'
        )
        temp_vbs = base_dir / "_temp_cf_shortcut.vbs"
        temp_vbs.write_text(vbs_content, encoding="utf-8")
        subprocess.run(["cscript", "//nologo", str(temp_vbs)], check=True)
        if temp_vbs.exists():
            temp_vbs.unlink()
        created.append(str(lnk_path))

print("Created shortcuts:", created)
