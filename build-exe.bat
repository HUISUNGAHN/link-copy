@echo off
chcp 65001 >nul
rem 링크 공유 PC 버전 EXE 빌드. 옵션: -OneFile  -RefreshBin  -NoShortcut
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\build-exe.ps1" %*
echo.
pause
