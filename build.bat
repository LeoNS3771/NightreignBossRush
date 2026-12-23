@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Gerando o mod a partir do config.ini ...
python -I scripts\build_mod.py --verify
if errorlevel 1 (
  echo.
  echo FALHOU. Veja a mensagem de erro acima.
) else (
  echo.
  echo Pronto: output\regulation.bin  ^(alteracoes em output\alteracoes.txt^)
  echo Rode instalar.bat para copiar para o jogo.
)
pause
