@echo off
rem Stops the PaperWise database. Stop the server itself with Ctrl+C in its window.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\db.ps1" stop
if errorlevel 1 pause
