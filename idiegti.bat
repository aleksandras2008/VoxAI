@echo off
cd /d "%~dp0"
set "PYEXE=%LocalAppData%\Programs\Python\Python311\python.exe"
py -3.11 --version >nul 2>&1 && goto launcher
if exist "%PYEXE%" goto direct
echo Python 3.11 nerastas, diegiamas per winget...
winget install --id Python.Python.3.11 -e --scope user
if exist "%PYEXE%" goto direct
echo Nepavyko. Idiek Python 3.11 is https://www.python.org/downloads/ ir paleisk is naujo.
pause
exit /b 1
:launcher
py -3.11 idiegti.py
goto end
:direct
"%PYEXE%" idiegti.py
:end
if errorlevel 1 echo Diegimas nutruko. Paleisk si faila dar karta: tesis nuo tos vietos.
pause
