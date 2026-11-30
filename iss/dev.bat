@echo off
setlocal enabledelayedexpansion

:: Set the lib up for development on Windows: venv-windows with this package installed editable with its dev extras
:: (Linux: `make dev`, venv-linux; ADR-0029). The venv is kept and reinstalled only when pyproject.toml changes (a copy
:: is kept in the venv). Run dev.bat at the repository root to set the whole checkout up.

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
    echo Creating lib venv...
    !PYTHON_CMD! -m venv venv-windows || (
        IF EXIST "venv-windows" RD /S /Q "venv-windows"
        echo Error: Could not create lib venv
        IF "%~1"=="" pause
        exit /b 1
    )
    echo Created venv
)

:: Install when pyproject.toml changed since the last install
fc /b pyproject.toml venv-windows\pyproject.toml >NUL 2>&1 || (
    echo Installing lib requirements...
    .\venv-windows\Scripts\python.exe -m pip install -e ".[dev,kafka,modbus]" || (
        echo Error: Could not install the lib in its venv
        IF "%~1"=="" pause
        exit /b 1
    )
    copy /y pyproject.toml venv-windows\pyproject.toml >NUL
    echo Installed lib requirements
)

echo Set up lib for development successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
