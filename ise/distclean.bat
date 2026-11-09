@echo off

:: Remove build outputs and the dev links (clean.bat) and the wheel cache (build\, the downloaded closures of the
:: coprocessor bundles, which the Linux build keeps between builds). The next build downloads them again.
:: RD doesn't set ERRORLEVEL when it fails, so the removal is checked afterwards (see clean.bat).

:: Change to the directory where this script lives
cd /d "%~dp0"

call "%~dp0clean.bat" no_pause || (
    echo Error: Could not clean extension
    IF "%~1"=="" pause
    exit /b 1
)

:: Change to the directory where this script lives
cd /d "%~dp0"

echo Removing the wheel cache...
set FAILED=
IF EXIST "build" (
    RD /S /Q "build"
    IF EXIST "build" set "FAILED=build"
)
:: The generated VS Code settings (dev.bat writes them again)
IF EXIST ".vscode\settings.json" DEL /Q ".vscode\settings.json"
IF DEFINED FAILED (
    echo Error: Could not remove "%FAILED%" completely: a program still has something in it open. Close it and run this again.
    IF "%~1"=="" pause
    exit /b 1
)

echo Distclean extension completed successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
