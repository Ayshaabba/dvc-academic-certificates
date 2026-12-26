@echo off
title Start website
cd /d "%~dp0network"
set "PY="
set "OPEN=--open"
py -3 -c "import sys;sys.exit(sys.version_info<(3,8))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys;sys.exit(sys.version_info<(3,8))" >nul 2>nul && set "PY=python"
if not defined PY wsl -d Ubuntu python3 -c "import sys;sys.exit(sys.version_info<(3,8))" >nul 2>nul && set "PY=wsl -d Ubuntu python3"
if not defined PY goto nopython
if not "%PY:wsl=%"=="%PY%" set "OPEN="
echo Using: %PY%
start "Node 1" /min cmd /k %PY% node.py --demo --name node1 --port 8011 --peers "http://127.0.0.1:8012,http://127.0.0.1:8013"
start "Node 2" /min cmd /k %PY% node.py --demo --name node2 --port 8012 --peers "http://127.0.0.1:8011,http://127.0.0.1:8013"
start "Node 3" /min cmd /k %PY% node.py --demo --name node3 --port 8013 --peers "http://127.0.0.1:8011,http://127.0.0.1:8012"
start "Website" /min cmd /k %PY% portal.py %OPEN%
if defined OPEN exit /b 0
ping -n 4 127.0.0.1 >nul
start "" http://127.0.0.1:8010
exit /b 0
:nopython
echo Python was not found. Install it from python.org and try again.
pause
