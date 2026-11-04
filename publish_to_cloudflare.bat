@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo =====================================================================
echo  [POWER SCRAPER] CLOUDFLARE PAGES EDGE PUBLISHER
echo =====================================================================
echo.

:: 1. Navigate to project root
cd /d "C:\Anti-Gravity-Core\pierres_power_scraper"

:: 2. Prevent restricted tunnel token from hijacking Wrangler OAuth session
set "CLOUDFLARE_API_TOKEN="
set "CLOUDFLARE_ACCOUNT_ID=e881391402a86760c75862defeea856d"

:: 3. Compile standalone Cloudflare bundle using isolated compiler
echo [1/3] Compiling standalone Cloudflare bundle (build_cloudflare.py)...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" build_cloudflare.py
) else (
    python build_cloudflare.py
)

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Map compilation failed. Aborting deployment.
    echo.
    pause
    exit /b %ERRORLEVEL%
)

:: 4. Verify Wrangler Authentication
echo.
echo [2/3] Checking Cloudflare Wrangler authentication...
call npx --yes wrangler whoami >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [NOTICE] Wrangler is not currently authenticated.
    echo Opening browser for Cloudflare 1-click authorization...
    call npx --yes wrangler login
    if !ERRORLEVEL! NEQ 0 (
        echo.
        echo [ERROR] Authentication was cancelled or failed.
        echo.
        pause
        exit /b !ERRORLEVEL!
    )
)

:: 5. Deploy directly to Cloudflare Pages global edge
echo.
echo [3/3] Deploying cloudflare_deploy to Cloudflare Pages (pierre-power-scraper)...
call npx --yes wrangler pages deploy cloudflare_deploy --project-name=pierre-power-scraper --branch=main --commit-dirty=true

if %ERRORLEVEL% EQU 0 (
    echo.
    echo =====================================================================
    echo  [SUCCESS] Live at https://pierrepowerscraper.ca
    echo  WWW:     https://www.pierrepowerscraper.ca
    echo  Direct:  https://pierre-power-scraper.pages.dev
    echo =====================================================================
    echo.
) else (
    echo.
    echo =====================================================================
    echo  [ERROR] Cloudflare Pages deployment failed. Check logs above.
    echo =====================================================================
    echo.
)

pause
