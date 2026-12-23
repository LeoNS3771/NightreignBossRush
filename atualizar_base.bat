@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Use isto SOMENTE depois que o jogo for atualizado e com o regulation.bin ORIGINAL (sem mod).
set /p "SRC=Caminho do regulation.bin original: "
python -I scripts\prepare_base.py "%SRC%"
pause
