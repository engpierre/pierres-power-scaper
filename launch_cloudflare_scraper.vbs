Set WshShell = CreateObject("WScript.Shell")
strPath = WshShell.CurrentDirectory
WshShell.Run """" & strPath & "\.venv\Scripts\pythonw.exe"" """ & strPath & "\web_server.py"" --port 8055 --no-tunnel", 0, False
WshShell.Run """" & strPath & "\cloudflared.exe"" tunnel run pierre-power-scraper", 0, False
Set WshShell = Nothing
