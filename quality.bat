@echo off

:: The code-quality tools on Windows, like the root `make quality` on Linux (ADR-0046; Extension Development > Code
:: Quality): with no argument, every tool over the three code trees, report only (never fails); with tool names
:: (ruff mypy vulture bandit interrogate radon audit deptry imports coverage), those tools, failing on findings,
:: like `make quality-<tool>`. The tools run from the lib's and the coprocessor's venv-windows (iss\dev.bat and
:: iscp\dev.bat create or refresh them with the `dev` extras); the driver is .github\scripts\quality.py. Nothing is
:: enforced from here: `make check` (Linux, CI) is where QUALITY_ENFORCE applies.

:: Change to the directory where this script lives
cd /d "%~dp0"

call "%~dp0iss\dev.bat" no_pause || (
    echo Error: Could not set the lib's venv up
    exit /b 1
)
cd /d "%~dp0"

call "%~dp0iscp\dev.bat" no_pause || (
    echo Error: Could not set the coprocessor's venv up
    exit /b 1
)
cd /d "%~dp0"

:: Find Python (the same probe as the other scripts)
set PYTHON_CMD=
FOR %%P IN (python py python3) DO (
    IF "%PYTHON_CMD%"=="" (
        %%P --version >NUL 2>&1 && set PYTHON_CMD=%%P
    )
)
IF "%PYTHON_CMD%"=="" (
    echo Error: No Python executable found. Ensure Python is installed and on PATH.
    exit /b 1
)

IF "%~1"=="" (
    %PYTHON_CMD% ".github\scripts\quality.py" --report
) ELSE (
    %PYTHON_CMD% ".github\scripts\quality.py" %*
)
exit /b %ERRORLEVEL%
