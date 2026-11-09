@echo off

:: Everything clean.bat removes, plus every venv of every subproject (both OSes', ADR-0029), the extension's wheel cache
:: and its generated VS Code settings, like `make distclean`: each subproject's distclean.bat, so a fresh checkout is
:: left. dev.bat sets it up again.

:: Change to the directory where this script lives
cd /d "%~dp0"

call "%~dp0clean.bat" no_pause || (
    echo Error: Could not clean
    IF "%~1"=="" pause
    exit /b 1
)
cd /d "%~dp0"

FOR %%s IN (ise docs iss iscp) DO (
    call "%~dp0%%s\distclean.bat" no_pause || (
        echo Error: Could not distclean %%s
        IF "%~1"=="" pause
        exit /b 1
    )
    cd /d "%~dp0"
)

echo Distclean completed successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
