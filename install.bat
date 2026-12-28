@echo off
cd /d "%~dp0"
set "PYEXE=%LocalAppData%\Programs\Python\Python311\python.exe"
py -3.11 --version >nul 2>&1 && goto launcher
if exist "%PYEXE%" goto direct
echo Python 3.11 not found, installing it with winget...
winget install --id Python.Python.3.11 -e --scope user
if exist "%PYEXE%" goto direct
echo Failed. Install Python 3.11 from https://www.python.org/downloads/ and run this file again.
pause
exit /b 1
:launcher
py -3.11 install.py
goto end
:direct
"%PYEXE%" install.py
:end
if errorlevel 1 echo Installation stopped. Run this file again: it continues from where it stopped.
pause
