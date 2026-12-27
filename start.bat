@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 LaTeX 在线编辑器...
python server.py
pause
