@echo off
chcp 65001 >nul
cd /d "%~dp0output"
where me3 >nul 2>nul
if errorlevel 1 (
  echo me3 ^(ModEngine 3^) nao esta instalado. Veja o README, secao "Etapa 2".
  pause
  exit /b 1
)
echo Abrindo Nightreign com Seamless Co-op + Boss Rush via me3 ...
me3 launch --profile nightreign-bossrush.me3
if errorlevel 1 pause
