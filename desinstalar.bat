@echo off
chcp 65001 >nul
setlocal
set "GAME=D:\Users\polen\Documents\games\ELDEN RING NIGHTREIGN"
if not "%~1"=="" set "GAME=%~1"
if not exist "%GAME%\regulation.bin.original" (
  set /p "GAME=Cole o caminho da pasta do jogo: "
)
if not exist "%GAME%\regulation.bin.original" ( echo Backup regulation.bin.original nao encontrado. & pause & exit /b 1 )
copy /Y "%GAME%\regulation.bin.original" "%GAME%\regulation.bin" >nul
echo regulation.bin original restaurado.
pause
