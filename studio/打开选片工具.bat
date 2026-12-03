@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
start "" "%~dp0选片工作台.exe" %*
exit /b %errorlevel%
