@echo off
title Stop Pierre's Power Scraper Cloudflare Tunnel
echo Stopping Cloudflare Tunnel and Power Scraper Web Server...
powershell -Command "Get-Process | Where-Object { $_.Name -match 'cloudflared' -or ($_.CommandLine -like '*web_server.py*') } | Stop-Process -Force -ErrorAction SilentlyContinue"
echo Done.
timeout /t 2 >nul
