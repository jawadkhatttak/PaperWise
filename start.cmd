@echo off
rem Starts PaperWise from cmd, PowerShell or a double-click.
rem The execution-policy bypass applies to this run only; no Windows setting is changed.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
if errorlevel 1 pause
