# FundPilot 部署说明

## 1. 本地运行

安装依赖：

```powershell
pip install -r requirements.txt
```

启动：

```powershell
python -m uvicorn core.api.app:app --host 0.0.0.0 --port 8000
```

另开终端启动 Streamlit UI：

```powershell
$env:FUNDPILOT_API_URL="http://127.0.0.1:8000"
python -m streamlit run app.py
```

或双击：

```text
start_fundpilot.bat
```

停止时可以关闭 Streamlit 命令行窗口，或运行 `stop_fundpilot.bat` 按提示释放 8501 端口。

## 2. 手机同 WiFi 访问

启动脚本会监听 `0.0.0.0:8501`。手机访问步骤：

1. 电脑和手机连接同一个 WiFi
2. 在电脑运行 `ipconfig`
3. 找到 WiFi 网卡 IPv4 地址
4. 手机打开 `http://电脑IPv4地址:8501`

如果手机打不开，通常是 Windows 防火墙未允许 Python 或当前网络不是同一局域网。

## 3. Render 部署

1. 将项目推送到 GitHub
2. 使用 `render.yaml` 创建 Blueprint
3. Render 会创建两个服务：
   - `fundpilot-api`：FastAPI 后端
   - `fundpilot-web`：Streamlit 前端
4. API Build Command:

```text
pip install -r requirements.txt
```

5. API Start Command:

```text
bash start_api.sh
```

6. Web Start Command:

```text
bash start.sh
```

7. Web 服务设置 `FUNDPILOT_API_URL=https://你的-api-域名`

可选环境变量：

```text
FUNDPILOT_MARKET_ALLOW_MOCK=true
FUNDPILOT_LLM_ENABLED=false
FUNDPILOT_LLM_PROVIDER=mock
FUNDPILOT_LLM_API_KEY=
FUNDPILOT_AUTH_MODE=real
```

API 服务挂载 `data/` 目录保存 SQLite。注意：免费实例可能休眠，需要长期保存数据时，请使用 Render Disk 或托管数据库。

## 4. Railway 部署

1. 新建 Railway Project
2. 连接 GitHub 仓库
3. 建议创建两个 service
4. API 启动命令：

```text
uvicorn core.api.app:app --host 0.0.0.0 --port=$PORT
```

5. Web 启动命令：

```text
streamlit run app.py --server.port=$PORT --server.address=0.0.0.0
```

6. Web service 设置 `FUNDPILOT_API_URL` 为 API service 的公网或内网地址

7. 部署完成后使用 Railway 提供的 Web 域名访问

API service 可设置 `FUNDPILOT_MARKET_ALLOW_MOCK=false` 关闭 mock 回退；关闭后公开数据源失败会直接提示数据获取失败。

云端多人内测建议设置：

```text
FUNDPILOT_AUTH_MODE=real
```

本地个人模式可保留默认 `mock`，只输入用户名即可进入。

Railway 的临时文件系统也可能不适合作为正式数据存储，正式版建议接数据库。

## 5. 云服务器部署

在 Ubuntu / Debian 服务器上：

```bash
git clone <your-repo-url>
cd fund-trend-tool
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn core.api.app:app --host 0.0.0.0 --port 8000
FUNDPILOT_API_URL=http://127.0.0.1:8000 streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

然后在安全组或防火墙中开放 8501 端口。

更稳的方式是使用 Nginx 反向代理到 8501，并用 systemd 管理 Streamlit 进程。

## 6. PORT 环境变量

本地默认端口可以继续用 Streamlit 的 `8501`。

云平台通常会注入 `PORT`。Streamlit `Procfile` 使用：

```text
web: streamlit run app.py --server.port=$PORT --server.address=0.0.0.0
```

API 可使用：

```text
uvicorn core.api.app:app --host 0.0.0.0 --port=$PORT
```

不要在云端写死 `localhost` 或 `8501`。

## 7. 数据持久化限制

FundPilot v2.5 主存储使用 SQLite：

- `data/fundpilot.db`

API 服务会自动创建 `data/` 目录和 SQLite 表。旧 JSON store 仍保留给兼容测试和迁移辅助，但不再作为主存储。

免费云平台的本地文件可能在休眠、重启、重新部署后被清空。正式生产版本建议改为：

- PostgreSQL
- SQLite + 挂载磁盘
- 对象存储
- 云数据库服务

## 8. 用户系统与公开访问

认证模式由环境变量控制：

```text
FUNDPILOT_AUTH_MODE=mock   # 本地默认，适合个人使用
FUNDPILOT_AUTH_MODE=real   # 云端多人内测，启用注册/密码登录
```

real 模式用户表包含 `id`、`username`、`email`、`password_hash`、`created_at`、`last_login_at`。密码使用 PBKDF2 hash 保存，不保存明文。所有基金池、关注列表、每日收益、用户记忆和投资画像均按 `user_id` 查询与写入，避免 A 用户看到 B 用户数据。

SQLite 适合 Beta 内测。公开上线建议：

- 使用 HTTPS
- 使用 PostgreSQL 或托管数据库
- 增加邮箱验证、密码重置、限流与审计日志

## 9. 真实行情与 mock 数据

v3 已接入可插拔行情 Provider：

- EastmoneyProvider：默认优先尝试
- AkshareProvider：仅在安装 AKShare 时尝试
- MockProvider：公开数据源失败时的测试回退

mock 回退必须标记 `data_source=mock`、`is_real_data=false`。如果不希望使用 mock，配置：

```text
FUNDPILOT_MARKET_ALLOW_MOCK=false
```

此时数据源失败会返回“基金数据获取失败，请稍后重试或手动录入”。

## 10. 跟踪指数与市场脉搏

API 新增：

```text
GET /api/market/tracking/{fund_code}
GET /api/market/tracking/portfolio?user_id=1
```

跟踪指数解析优先使用 provider 基金档案，失败后使用内置映射表。内置映射只解决“这只基金大致跟踪哪个指数/主题”，不等于真实行情。如果无法确认指数代码，系统不会编造代码；若实时指数数据获取失败，接口返回 `is_real_data=false`、`change_pct=null`，前端显示“暂无实时数据”。

组合市场脉搏只纳入满足以下条件的持仓：

- 有持仓金额
- 有跟踪指数或主题指数
- 拿到真实实时 `change_pct`

估算公式：

```text
portfolio_estimated_change_pct =
sum(holding_amount * tracking_index_change_pct) / sum(holding_amount)

portfolio_estimated_profit =
total_holding_amount * portfolio_estimated_change_pct / 100
```

这只是盘中参考，不等于基金最终净值，也不构成投资建议。云端部署时不需要新增环境变量；如果行情源不可用，界面会降级显示缺失项。

## 11. LLM 环境变量

LLM 默认关闭。可选配置：

```text
FUNDPILOT_LLM_ENABLED=true
FUNDPILOT_LLM_PROVIDER=mock
FUNDPILOT_LLM_API_KEY=
```

`FUNDPILOT_LLM_PROVIDER` 可填写 `mock`、`openai`、`deepseek`、`qwen`。当前远端 provider 只预留接口，LLM 只能解释已有趋势和风险，不允许编造行情或输出绝对投资建议。

## 12. 下一阶段计划

- 行情缓存和限流
- 更完整的基金档案 / 跟踪指数自动识别
- 更完整的基金搜索/自动补全
- LLM 解释审计和提示词安全
- PostgreSQL / 用户登录
- 多组合管理
- 导出 CSV / Excel

## 投资免责声明

所有分析仅供辅助参考，不构成投资建议，不保证预测准确，不承诺收益。
