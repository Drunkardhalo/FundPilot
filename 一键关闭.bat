@echo off
chcp 65001 >nul

echo FundPilot 停止助手
echo.
echo 推荐方式: 关闭正在运行 Streamlit 的命令行窗口，或在窗口中按 Ctrl+C。
echo.
echo 如需释放 8501 端口，本脚本只会尝试结束监听 8501 的进程，不会批量结束 Python。
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8501" ^| findstr "LISTENING"') do (
  echo 发现 8501 端口进程 PID %%p
  choice /C YN /M "是否结束该进程"
  if errorlevel 2 (
    echo 已取消。
  ) else (
    taskkill /PID %%p /F
  )
)
echo 完成。
pause
