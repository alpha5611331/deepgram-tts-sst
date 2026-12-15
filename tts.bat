@echo off
rem Runs tts.py with the Python from VENV (default: the facefusion venv next to this repo).
if "%VENV%"=="" set "VENV=%~dp0..\facefusion\.venv"
"%VENV%\Scripts\python.exe" "%~dp0tts.py" %*
