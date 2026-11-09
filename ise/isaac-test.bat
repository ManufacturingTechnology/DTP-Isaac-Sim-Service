@echo off
setlocal

:: Tier 3 on Windows: run Isaac Sim headless from the install behind the ise\isaac-sim link with the extension
:: enabled and check it (the extension starts, the lib imports from pip_prebundle at the extension's version, the
:: running Isaac Sim, Python and OpenUSD equal the environment record, the four APIs answer, the coprocessor's
:: version equals the extension's within its launch path's budget), collecting Kit's log into ise\build\isaac-test\.
:: The same as `make isaac-test` on Linux (docs: Extension Development > Build and Release, "Tests"). Arguments are
:: passed through: `isaac-test.bat dist\amt_dtp_ise-<v>-windows-x86_64.zip` tests a built zip instead of ise\exts;
:: `--timeout SEC`, `--out DIR`, `--help`. Runs .github\scripts\isaac-test.py with Isaac Sim's own interpreter, so no
:: system Python is needed. Slow (minutes, a GPU) and it needs ports 8011-8014 free: close Isaac Sim first. A pass is
:: not recorded in the repository: say in the PR or the release notes which platforms it covered (ADR-0047).

cd /d "%~dp0.."

set "ISAAC_PYTHON=ise\isaac-sim\kit\python\python.exe"
IF NOT EXIST "%ISAAC_PYTHON%" (
    echo Error: %ISAAC_PYTHON% not found. Create the ise\isaac-sim link to your Isaac Sim install first:
    echo   mklink /D ise\isaac-sim ^<Isaac Sim install directory^>   ^(or mklink /J, which needs no privilege^)
    IF "%~1"=="" pause
    exit /b 1
)

"%ISAAC_PYTHON%" -I ".github\scripts\isaac-test.py" %*
set "RESULT=%ERRORLEVEL%"

IF "%~1"=="" pause
exit /b %RESULT%
