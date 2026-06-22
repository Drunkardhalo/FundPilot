# FundPilot 修复报告

## 1. 修复了什么 bug

- 修复页面因 `FundPilotAPIClient` 运行态缺少 `market_fund_history` 导致的 `AttributeError`。
- 为 `app.py` 增加安全历史净值获取包装：即使运行态 client 方法缺失或请求失败，也只显示“历史数据不足，需手动补充”，不再让页面崩溃。
- 补齐历史净值 API 的标准返回结构。
- 强化登录页：`FUNDPILOT_AUTH_MODE=real` 时显示真实登录/注册 UI；`mock` 模式下保留本地个人登录，并提示 real 模式已准备。

## 2. 修改文件列表

- `app.py`
- `core/api/client.py`
- `core/api/market_api.py`
- `tests/test_app_rendering.py`
- `tests/test_v3_market_forecast_llm.py`
- `CODEX_REPORT.md`

## 3. market_fund_history 如何实现

`FundPilotAPIClient.market_fund_history(code, days=120)` 调用：

```text
GET /api/market/fund/{code}/history?days=120
```

后端 `core/api/market_api.py` 提供：

```text
GET /api/market/fund/{code}/history
```

成功返回包含：

- `ok`
- `fund_code`
- `days`
- `history`
- `data_source`
- `is_real_data`
- `structure`

失败时返回 `ok=false`、`history=[]`、`is_real_data=false`、`message="历史净值数据获取失败"`。

`app.py` 通过 `fetch_market_history()` 统一调用；如果 client 方法不存在或异常，自动降级到 provider fallback，再失败则返回空历史结构。

## 4. 登录/注册 UI 如何修改

- `FUNDPILOT_AUTH_MODE=mock`：保留本地用户名登录，适合个人本地使用。
- `FUNDPILOT_AUTH_MODE=real`：显示“登录 / 注册”两个 tab。
- 登录字段：用户名或邮箱、密码。
- 注册字段：注册用户名、邮箱、设置密码、确认密码。
- 密码通过后端 PBKDF2 hash 保存，不保存明文。
- 登录成功后继续生成 toast：“欢迎回来，{username}”。

## 5. pytest 结果

```text
148 passed, 1 warning
```

warning 来自 FastAPI/Starlette TestClient 的 deprecation warning，不影响当前功能。

## 6. 本地页面 smoke test 结果

- 已重新启动 Streamlit：

```text
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

- `http://127.0.0.1:8501/` 返回 `200 OK`。
- 页面可打开 `http://localhost:8501`。
- 已在页面路径验证 `自动获取基金数据` 区域不再出现 `AttributeError`、`market_fund_history` 或 `object has no attribute`。
- 已验证 real auth 模式下登录页显示“用户名或邮箱 / 密码”，并存在“注册”tab；测试覆盖注册用户名、邮箱、设置密码、确认密码字段。

## 7. 仍存在的问题

- 浏览器自动点击 Streamlit 某些控件时偶发等待超时，但页面状态检查和 AppTest 均正常。
- 历史净值依赖公开 provider，网络或数据源失败时会显示历史数据不足，不会伪造。
- SQLite 适合 Beta 内测；公开多用户正式上线仍建议 PostgreSQL。

## 8. 下一步建议

- 将认证 session 从本地 JSON 逐步迁移到 API token / cookie 管理。
- 为 real 模式增加邮箱验证、密码重置、登录限流。
- 给历史净值 provider 增加缓存，降低公开数据源请求压力。
- 云端多人使用前建议启用 HTTPS，并迁移到 PostgreSQL。
