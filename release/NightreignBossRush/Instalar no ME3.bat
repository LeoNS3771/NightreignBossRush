@echo off
chcp 65001 >nul
powershell -STA -NoProfile -ExecutionPolicy Bypass -File "%~dp0ferramentas\me3_perfil.ps1" -Acao instalar
echo.
pause
