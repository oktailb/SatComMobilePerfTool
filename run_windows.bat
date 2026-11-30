@echo off
REM ==============================================================================
REM Helicopter SatCom Benchmark — Windows Launcher & Standalone Builder
REM   run_windows.bat          -> Runs standalone .exe if built, or Python from .venv
REM   run_windows.bat --build  -> Builds standalone Windows portable .exe & .zip
REM ==============================================================================
setlocal
cd /d "%~dp0"

if "%1"=="--build" (
    python build_standalone.py
    goto :eof
)

if exist "dist\HelicopterSatComBench\HelicopterSatComBench.exe" (
    start "" "dist\HelicopterSatComBench\HelicopterSatComBench.exe" %*
    goto :eof
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py %*
) else (
    python main.py %*
)
