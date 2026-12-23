@echo off
chcp 65001 >nul
setlocal
set "GAME=D:\Users\polen\Documents\games\ELDEN RING NIGHTREIGN"
if not "%~1"=="" set "GAME=%~1"
if not exist "%GAME%\nightreign.exe" (
  echo Pasta do jogo nao encontrada: %GAME%
  set /p "GAME=Cole o caminho da pasta do jogo (onde fica nightreign.exe): "
)
if not exist "%GAME%\nightreign.exe" ( echo nightreign.exe nao encontrado. & pause & exit /b 1 )
set "MOD=%~dp0output\regulation.bin"
if not exist "%MOD%" ( echo output\regulation.bin nao existe. Rode build.bat primeiro. & pause & exit /b 1 )
if not exist "%GAME%\regulation.bin.original" (
  copy /Y "%GAME%\regulation.bin" "%GAME%\regulation.bin.original" >nul
  echo Backup criado: regulation.bin.original
)
copy /Y "%MOD%" "%GAME%\regulation.bin" >nul || ( echo Falha ao copiar. & pause & exit /b 1 )
echo Mod instalado em %GAME%
echo Abra o jogo pelo nrsc_launcher.exe (Seamless Co-op). Os dois jogadores precisam do mesmo regulation.bin.
pause
