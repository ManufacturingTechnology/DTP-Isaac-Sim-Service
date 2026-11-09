@echo off
setlocal

:: Regenerate the Isaac Sim environment record (ise\exts\amt.dtp.ise\config\isaac-sim.toml) from the Isaac Sim
:: install behind the ise\isaac-sim symlink, on Windows: the same as `make isaac-record` on Linux (or in WSL, which
:: can run this install's python.exe too). Arguments are passed through: `isaac-record.bat --check` only compares
:: and prints the diff. Runs .github\scripts\isaac-record.py with Isaac Sim's own interpreter, so no system Python
:: is needed. Committing the changed record is the decision to support a new Isaac Sim version (docs: Extension
:: Development > Upgrading Isaac Sim).

cd /d "%~dp0.."

set "ISAAC_PYTHON=ise\isaac-sim\kit\python\python.exe"
IF NOT EXIST "%ISAAC_PYTHON%" (
    echo Error: %ISAAC_PYTHON% not found. Create the ise\isaac-sim link to your Isaac Sim install first:
    echo   mklink /D ise\isaac-sim ^<Isaac Sim install directory^>   ^(or mklink /J, which needs no privilege^)
    IF "%~1"=="" pause
    exit /b 1
)

"%ISAAC_PYTHON%" -I ".github\scripts\isaac-record.py" %*
set "RESULT=%ERRORLEVEL%"

IF "%~1"=="" pause
exit /b %RESULT%
