@echo off
rem Zapusk GUI dvoinym klikom. Nuzhen uv ili Python 3.10+.
cd /d "%~dp0"
where uv >nul 2>nul
if %errorlevel%==0 (
  uv run print-label-gui %*
  goto :end
)
if not exist .venv\Scripts\print-label-gui.exe (
  py -3 -m venv .venv || goto :fail
  .venv\Scripts\python -m pip install -q -e . || goto :fail
)
.venv\Scripts\print-label-gui %*
goto :end
:fail
echo Ne udalos ustanovit zavisimosti. Ustanovite Python 3.10+ s python.org ili uv.
pause
:end
