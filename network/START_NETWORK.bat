@echo off
title Start network
cd /d "%~dp0"
set "PY="
py -3 -c "import sys;sys.exit(sys.version_info<(3,8))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys;sys.exit(sys.version_info<(3,8))" >nul 2>nul && set "PY=python"
if not defined PY wsl -d Ubuntu python3 -c "import sys;sys.exit(sys.version_info<(3,8))" >nul 2>nul && set "PY=wsl -d Ubuntu python3"
if not defined PY goto nopython
echo Using: %PY%
start "Node 1" cmd /k %PY% node.py --demo --name node1 --port 8001 --peers "http://127.0.0.1:8002,http://127.0.0.1:8003"
start "Node 2" cmd /k %PY% node.py --demo --name node2 --port 8002 --peers "http://127.0.0.1:8001,http://127.0.0.1:8003"
start "Node 3" cmd /k %PY% node.py --demo --name node3 --port 8003 --peers "http://127.0.0.1:8001,http://127.0.0.1:8002"
start "Portal" cmd /k %PY% portal.py
ping -n 7 127.0.0.1 >nul
start "" http://127.0.0.1:8000
exit /b 0
:nopython
echo Python was not found. Send Claude a screenshot of this window.
pause
