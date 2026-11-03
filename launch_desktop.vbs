Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Anti-Gravity-Core\pierres_power_scraper"
WshShell.Run """C:\Anti-Gravity-Core\pierres_power_scraper\.venv\Scripts\pythonw.exe"" ""C:\Anti-Gravity-Core\pierres_power_scraper\main.py""", 1, False
