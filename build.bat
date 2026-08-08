@echo off
REM ============================================================
REM PC-Monitor 打包脚本
REM 依赖: conda 环境 llm (Python 3.12) + pyinstaller
REM 产物: dist\PC-Monitor.exe (单文件、无控制台窗口)
REM ============================================================
setlocal
cd /d "%~dp0"

echo [1/3] 清理旧构建...
if exist build rmdir /s /q build
if exist dist\PC-Monitor.exe del /f /q dist\PC-Monitor.exe

echo [2/3] PyInstaller 打包...
call conda run -n llm python -m PyInstaller --noconfirm --clean ^
  --onefile --noconsole ^
  --name PC-Monitor ^
  --icon ui\app.ico ^
  --hidden-import pynvml ^
  --hidden-import pystray._win32 ^
  --hidden-import PIL.ImageTk ^
  main.py
if errorlevel 1 (
  echo 打包失败！
  exit /b 1
)

echo [3/3] 拷贝 PresentMon 到 exe 同目录...
if exist bin\PresentMon.exe copy /y bin\PresentMon.exe dist\ >nul

echo.
echo 完成！产物: dist\PC-Monitor.exe
echo 运行: dist\PC-Monitor.exe
endlocal
