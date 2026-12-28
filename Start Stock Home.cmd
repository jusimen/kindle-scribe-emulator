@echo off
setlocal DisableDelayedExpansion
rem A checkout in Explorer's Linux folder belongs to a specific distribution.
set "distro="
for /f "tokens=1,2,* delims=\" %%A in ("%~dp0.") do (
    if /i "%%A"=="wsl.localhost" set "distro=%%B"
    if /i "%%A"=="wsl$" set "distro=%%B"
    set "folder=%%C"
)
if defined distro (
    wsl.exe --distribution "%distro%" --cd "/%folder:\=/%" --exec /bin/sh ./start.sh
) else (
    wsl.exe --cd "%~dp0." --exec /bin/sh ./start.sh
)
if errorlevel 1 (
    echo Check WSL 2, the Linux packages and the local Kindle inputs in README.md.
    pause
    exit /b 1
)
