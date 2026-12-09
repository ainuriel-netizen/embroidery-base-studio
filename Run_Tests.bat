@echo off
setlocal
cd /d "%~dp0"
if not exist "app.py" goto folderfail
if not exist ".venv\Scripts\python.exe" (
  py -3.13 -m venv .venv
  if errorlevel 1 goto fail
)
rem Use the verified installation path first; no nested CMD quoting.
set "PYBASE=%LOCALAPPDATA%\Programs\Python\Python313"
if exist "%PYBASE%\tcl\tcl8.6\init.tcl" if exist "%PYBASE%\tcl\tk8.6\tk.tcl" goto settk
rem Fallback: read base_prefix from a temporary file instead of FOR command substitution.
set "BASEFILE=%TEMP%\ebs-base-%RANDOM%-%RANDOM%.txt"
".venv\Scripts\python.exe" -c "import sys; print(sys.base_prefix)" > "%BASEFILE%"
if errorlevel 1 goto fail
set "PYBASE="
set /p "PYBASE=" < "%BASEFILE%"
del "%BASEFILE%"
:settk
set "TCL_LIBRARY=%PYBASE%\tcl\tcl8.6"
set "TK_LIBRARY=%PYBASE%\tcl\tk8.6"
if not exist "%TCL_LIBRARY%\init.tcl" goto tkfail
if not exist "%TK_LIBRARY%\tk.tcl" goto tkfail
".venv\Scripts\python.exe" -c "import tkinter as tk; r=tk.Tk(); r.withdraw(); r.destroy()"
if errorlevel 1 goto tkfail
if not exist ".venv\installed.ok" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
  echo OK>.venv\installed.ok
)
".venv\Scripts\python.exe" run_tests.py
set "TESTCODE=%ERRORLEVEL%"
echo Report: %CD%\test_report.txt
pause
exit /b %TESTCODE%
:folderfail
echo Put this BAT file next to app.py.
goto fail
:tkfail
echo Tcl/Tk initialization failed.
echo Python base: %PYBASE%
echo TCL_LIBRARY: %TCL_LIBRARY%
echo TK_LIBRARY: %TK_LIBRARY%
:fail
echo Launch failed. See the message above.
pause
exit /b 1
