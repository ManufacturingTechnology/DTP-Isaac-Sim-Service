@echo off

:: Remove the build outputs of the whole checkout, like `make clean`: dist\ at the root and each subproject's clean.bat
:: (the venvs, the extension's wheel cache and the generated VS Code settings are kept; distclean.bat removes them).
:: RD doesn't set ERRORLEVEL when it fails, so the removal is checked afterwards (see the subprojects' scripts).

:: Change to the directory where this script lives
cd /d "%~dp0"

set FAILED=
IF EXIST "dist" (
    echo Removing dist...
    RD /S /Q "dist"
    IF EXIST "dist" ( set FAILED=1 ) ELSE ( echo Removed dist )
)
IF DEFINED FAILED (
    echo Error: Could not remove "dist" completely: a program still has something in it open. Close it and run this again.
    IF "%~1"=="" pause
    exit /b 1
)

FOR %%s IN (ise docs iscp iss) DO (
    call "%~dp0%%s\clean.bat" no_pause || (
        echo Error: Could not clean %%s
        IF "%~1"=="" pause
        exit /b 1
    )
    cd /d "%~dp0"
)

echo Clean completed successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
