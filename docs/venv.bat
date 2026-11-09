@ECHO off
setlocal enabledelayedexpansion

:: Create or update the docs venv (venv-windows) with Windows' own Python, like `make venv` (venv-linux; ADR-0029):
:: requirements reinstalled only when requirements.txt differs from the copy kept in the venv. dev.bat serves the
:: site after running this; dev.bat at the repository root runs it for a whole checkout.

:: Change to the directory where this script lives
cd /d "%~dp0"

:: Find Python (the same probe as the coprocessor's install.bat)
set PYTHON_CMD=
FOR %%P IN (python py python3) DO (
    IF "!PYTHON_CMD!"=="" (
        %%P --version >NUL 2>&1 && set PYTHON_CMD=%%P
    )
)
IF "!PYTHON_CMD!"=="" (
    echo Error: No Python executable found. Ensure Python is installed and on PATH.
    IF "%~1"=="" pause
    exit /b 1
)

:: Create the virtual environment if it doesn't exist
IF NOT EXIST "venv-windows\Scripts\python.exe" (
    echo Creating docs venv...
    !PYTHON_CMD! -m venv venv-windows || (
        echo Error: Could not create docs venv
        IF "%~1"=="" pause
        exit /b 1
    )
    echo Created venv
)

:: Install requirements when requirements.txt changed since the last install (a copy is kept in the venv)
fc /b requirements.txt venv-windows\requirements.txt >NUL 2>&1 || (
    echo Installing docs requirements...
    .\venv-windows\Scripts\python.exe -m pip install -r requirements.txt || (
        echo Error: Could not install docs requirements
        IF "%~1"=="" pause
        exit /b 1
    )
    copy /y requirements.txt venv-windows\requirements.txt >NUL
)

echo Set up docs venv successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
