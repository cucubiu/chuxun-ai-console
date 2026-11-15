@echo off
setlocal
chcp 65001 >nul
title Local AI Console

rem ASCII only in this file: cmd misparses UTF-8 Chinese lines after chcp 65001.
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] python not found in PATH. Install Python 3.9+ first.
  pause
  exit /b 1
)

set CONSOLE_EXIT=0
python "%~dp0console_server.py" %*
set CONSOLE_EXIT=%errorlevel%

if not "%CONSOLE_EXIT%"=="0" (
  echo.
  echo [HINT] start failed, exit code %CONSOLE_EXIT%.
  echo        If the port is busy, check it by port ^(not by process name^):
  echo        Get-NetTCPConnection -State Listen -LocalPort 9000
  pause
)

endlocal & exit /b %CONSOLE_EXIT%
