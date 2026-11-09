@ECHO off
setlocal enabledelayedexpansion

:: Serve the DEVELOPER site (the user docs public\ plus the agent knowledge base agents\ and the local scratch\, from
:: mkdocs.dev.yml), like `make dev`, with Windows' own Python, in venv-windows (`make` uses venv-linux; ADR-0029).
:: Open http://127.0.0.1:4000/ in a browser; Ctrl+C stops the server.

:: Change to the directory where this script lives
cd /d "%~dp0"

:: Read the version from extension.toml: exactly one line starting with `version =`, as read-version.sh requires
set "VERSION_FILE=..\ise\exts\amt.dtp.ise\config\extension.toml"
set VERSION_COUNT=0
FOR /F "tokens=2 delims== " %%V IN ('findstr /R /B /C:"version *=" "%VERSION_FILE%"') DO (
    set "BUILD_VERSION=%%~V"
    set /A VERSION_COUNT+=1
)
IF NOT "!VERSION_COUNT!"=="1" (
    echo Error: expected exactly one version assignment in %VERSION_FILE%, found !VERSION_COUNT!
    IF "%~1"=="" pause
    exit /b 1
)

:: Create or update the venv (venv.bat; the root dev.bat runs it without serving)
call "%~dp0venv.bat" no_pause || (
    echo Error: Could not set up the docs venv
    IF "%~1"=="" pause
    exit /b 1
)
cd /d "%~dp0"

:: The staging tree of the developer site (hooks\dev_stage.py fills it; mkdocs needs the folder to exist first)
IF NOT EXIST ".dev\docs" mkdir ".dev\docs"

set "SITE_NAME=AMT DTP Isaac Sim Service (ISS) v!BUILD_VERSION!"
echo SITE_NAME: !SITE_NAME!
.\venv-windows\Scripts\mkdocs.exe serve --livereload -a 127.0.0.1:4000 -f mkdocs.dev.yml || (
    echo Error: mkdocs serve failed
    IF "%~1"=="" pause
    exit /b 1
)

:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
