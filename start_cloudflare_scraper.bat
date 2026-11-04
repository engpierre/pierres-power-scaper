@echo off
title Pierre's Power Scraper — Cloudflare Live Tunnel
color 0b
echo ============================================================
echo   Starting Pierre's Power Scraper — Cloudflare Live Tunnel
echo ============================================================
echo   DOMAIN:      https://pierrepowerscraper.ca
echo   LOCAL PORT:  http://localhost:8055
echo ============================================================
cd /d "%~dp0"

echo https://pierrepowerscraper.ca > remote_url.txt

:: 1. Launch Web Server in background window
start "PowerScraper Web Backend" /B ".venv\Scripts\python.exe" web_server.py --port 8055 --no-tunnel

:: 2. Launch Cloudflare Tunnel
echo Connecting Cloudflare edge tunnel...
".\cloudflared.exe" tunnel run pierre-power-scraper

pause
