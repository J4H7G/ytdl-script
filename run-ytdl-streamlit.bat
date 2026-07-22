@echo off
title YouTube Downloader (Streamlit)
color 0A

set "VENV_DIR=%~dp0.venv"
set "SCRIPT_DIR=%~dp0"

REM Install deno if not already available (needed by yt-dlp for YouTube JS)
where deno >nul 2>&1
if errorlevel 1 (
    echo Installing deno...
    powershell -Command "irm https://deno.land/install.ps1 | iex"
    set "PATH=%USERPROFILE%\.deno\bin;%PATH%"
)

if not exist "%VENV_DIR%\Scripts\activate.bat" (
    echo Creating virtual environment...
    python -m venv "%VENV_DIR%"
    call "%VENV_DIR%\Scripts\activate.bat"
    echo Installing dependencies...
    pip install -r "%SCRIPT_DIR%requirements.txt"
) else (
    call "%VENV_DIR%\Scripts\activate.bat"
)

echo Starting YouTube Downloader...
streamlit run "%SCRIPT_DIR%ytdl-streamlit.py"
