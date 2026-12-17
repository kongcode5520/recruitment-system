@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
title 招新管理系统
echo 正在启动招新管理系统（waitress 多线程模式）...
echo.

rem ---- 优先用 py 启动器：它指向装好依赖的那套 Python 3 ----
where py >nul 2>&1
if errorlevel 1 goto USE_PYTHON
py -3 -c "import sys, waitress, flask, flask_compress; print(sys.executable)" >nul 2>&1
if errorlevel 1 goto USE_PYTHON

echo 使用解释器：py -3
py -3 start.py
goto FINISH

:USE_PYTHON
echo 未找到可用的 py -3 环境，改用当前 PATH 中的 python。
echo 若随后报 ModuleNotFoundError，请执行：
echo   python -m pip install -r requirements.txt
echo.
python start.py

:FINISH
set RC=%errorlevel%
echo.
if not "%RC%"=="0" (
  echo 启动失败（退出码 %RC%）。请按顺序检查：
  echo   1^) 依赖：py -3 -m pip install -r requirements.txt
  echo   2^) 数据库：net start MySQL84
  echo   3^) 端口：netstat -ano ^| findstr :5000
  echo   4^) 把本窗口的完整报错文字发给开发者
)
echo.
pause
