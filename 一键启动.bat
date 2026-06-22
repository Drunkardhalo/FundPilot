@echo off
chcp 65001 >nul
title FundPilot Dashboard

echo FundPilot 基金领航正在启动...
echo.
echo 本机访问地址: http://localhost:8501
echo 手机同 WiFi 访问方式:
echo 1. 在 Windows 中运行 ipconfig
echo 2. 找到当前 WiFi 的 IPv4 地址
echo 3. 在手机浏览器打开 http://你的IPv4地址:8501
echo.

cd /d E:\AIProjects\FundPilot
start "" "http://localhost:8501"
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501

pause
