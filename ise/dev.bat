@echo off

:: Set the extension up for development on Windows (Linux: `make dev`): pip_prebundle with the prebundled packages and
:: the lib's source linked in, the coprocessor linked, the VS Code settings generated from the installed Isaac Sim, and
:: the environment record compared. The lib's and the coprocessor's own venvs are set up by their dev.bat scripts,
:: which dev.bat at the repository root runs before this one (run that for a whole checkout). Needs the isaac-sim link.

:: Change to the directory where this script lives
cd /d "%~dp0"

:: The isaac-sim link is required: the record check and the VS Code generation read the install through it
IF NOT EXIST "isaac-sim\kit\python\python.exe" (
    echo Error: isaac-sim\kit\python\python.exe not found. Link your Isaac Sim install first, from this directory:
    echo   mklink /D isaac-sim ^<Isaac Sim install directory^>   ^(or mklink /J, which needs no privilege^)
    IF "%~1"=="" pause
    exit /b 1
)

call "%~dp0clean.bat" no_pause || (
    echo Error: Could not clean extension
    IF "%~1"=="" pause
    exit /b 1
)

:: Change to the directory where this script lives
cd /d "%~dp0"

:: Move to extension directory
cd "exts\amt.dtp.ise\" || (
    echo Error: Could not change directory to "exts\amt.dtp.ise\"
    IF "%~1"=="" pause
    exit /b 1
)

:: Install the prebundled packages
echo Creating extension pip_prebundle...
python -m pip install -r config/requirements.txt --target ./pip_prebundle || (
    echo Error: Could not install the prebundled packages into pip_prebundle
    IF "%~1"=="" pause
    exit /b 1
)
echo Created extension pip_prebundle

:: Link the lib's source package into pip_prebundle, where a build installs the lib wheel (the namespace folders
:: amt\dtp have no __init__.py, so Python merges them with the extension's own amt\dtp\ise). A junction's target is
:: resolved against this directory when it is created.
mkdir "pip_prebundle\amt\dtp" || (
    echo Error: Could not create "pip_prebundle\amt\dtp"
    IF "%~1"=="" pause
    exit /b 1
)
mklink /J "pip_prebundle\amt\dtp\iss" "..\..\..\iss\src\amt\dtp\iss" || (
    echo Error: Could not create the link "pip_prebundle\amt\dtp\iss"
    IF "%~1"=="" pause
    exit /b 1
)

:: Link the coprocessor's source folder in place of the built coprocessor folder
mklink /J "coprocessor" "..\..\..\iscp\" || (
    echo Error: Could not create the link "coprocessor"
    IF "%~1"=="" pause
    exit /b 1
)

:: Generate the VS Code settings (.vscode\settings.json, gitignored) from .vscode\settings.template.json and the
:: installed Isaac Sim's own list, with Isaac Sim's interpreter (so no system Python is needed for it)
cd /d "%~dp0"
"isaac-sim\kit\python\python.exe" -I "..\.github\scripts\vscode-settings.py" || (
    echo Error: Could not generate .vscode\settings.json
    IF "%~1"=="" pause
    exit /b 1
)

:: Compare the installed Isaac Sim with the committed environment record: the diff is printed, nothing is written and
:: nothing fails (ise\isaac-record.bat rewrites the record on purpose)
"isaac-sim\kit\python\python.exe" -I "..\.github\scripts\isaac-record.py" --check

echo Set up extension for development successfully
:: Pause if arg not specified
IF "%~1"=="" (
    pause
)
