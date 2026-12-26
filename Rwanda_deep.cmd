@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
set "OUT=%~dp0Downloaded_Reports"
if exist "%~dp0webscrapper\Scripts\python.exe" (
    set "PYTHON=%~dp0webscrapper\Scripts\python.exe"
) else if exist "%~dp0..\webscrapper\Scripts\python.exe" (
    set "PYTHON=%~dp0..\webscrapper\Scripts\python.exe"
    set "OUT=%~dp0..\Downloaded_Reports"
)
"%PYTHON%" banks.py --country Rwanda --deep --headed --start 2000 --out "%OUT%"
set "STATUS=%ERRORLEVEL%"
echo Review the CSV files under "%OUT%\Rwanda"
if not "%STATUS%"=="0" echo Warnings or errors were recorded. Check errors.csv and the terminal.
pause
exit /b %STATUS%
