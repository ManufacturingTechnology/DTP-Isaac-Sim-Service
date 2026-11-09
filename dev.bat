@echo off

:: Set the whole checkout up for development on Windows, like `make dev` on Linux (build spec §9 D1, ADR-0041): each
:: subproject's own dev script in dependency order: the lib's venv (iss\dev.bat) and the coprocessor's (iscp\dev.bat),
:: both venv-windows with editable installs; the docs venv (docs\venv.bat); then the extension (ise\dev.bat):
:: pip_prebundle with the lib linked in, the coprocessor linked, ise\.vscode\settings.json generated from the
:: installed Isaac Sim, and the environment record compared (the diff is printed, never written). Running it again
:: refreshes everything and fails on nothing. It needs the ise\isaac-sim link: everything that reads the install finds
:: it there, so it refuses without it.

:: Change to the directory where this script lives
cd /d "%~dp0"

IF NOT EXIST "ise\isaac-sim\" (
    echo Error: ise\isaac-sim is missing. Link your Isaac Sim install there first:
    echo   mklink /D ise\isaac-sim ^<Isaac Sim install directory^>   ^(or mklink /J, which needs no privilege^)
    IF "%~1"=="" pause
    exit /b 1
)

call "%~dp0iss\dev.bat" no_pause || (
    echo Error: Could not set the lib up
    IF "%~1"=="" pause
    exit /b 1
)
cd /d "%~dp0"

call "%~dp0iscp\dev.bat" no_pause || (
    echo Error: Could not set the coprocessor up
    IF "%~1"=="" pause
    exit /b 1
)
cd /d "%~dp0"

call "%~dp0docs\venv.bat" no_pause || (
    echo Error: Could not set the docs venv up
    IF "%~1"=="" pause
    exit /b 1
)
cd /d "%~dp0"

call "%~dp0ise\dev.bat" no_pause || (
    echo Error: Could not set the extension up
    IF "%~1"=="" pause
    exit /b 1
)
cd /d "%~dp0"

echo Set up the checkout for development successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
