# FundPilot 基金领航

当前版本：FundPilot v3.2 跟踪指数 / 市场脉搏版

AI 不替你做决定，但帮你看清组合、记录收益、发现机会。

> 当前为 Beta 内测版本，数据主要来自用户录入与截图识别。所有分析仅供辅助参考，不构成投资建议。

## 项目简介

FundPilot 是一个轻量金融分析系统：Streamlit 负责 UI，FastAPI 负责 API，SQLite 负责本地/挂载盘持久化。它用来记录基金持仓、识别截图字段、维护关注基金、记录每日收益，并基于用户投资画像做组合诊断和可研究方向提示。

当前版本可尝试读取公开基金数据源，LLM 解释层默认关闭、可选启用。行情获取失败时会明确提示失败或标记为 mock，不伪造真实趋势图。

## 已有功能

- 持仓基金池：手动录入、截图识别、待提交队列、提交全部、编辑/重置/删除
- 趋势推演：趋势评分、风险评分、上涨/震荡/下跌概率、保守/平衡/激进三种预测风格
- 截图识别：识别基金名称、代码、净值、涨跌幅、收益字段；无关图片会被过滤
- 投资画像：金额区间、投资周期、最大回撤、风险偏好、偏好赛道、定投状态
- 组合诊断：组合评分、组合类型、主要优点、主要问题、风险来源、画像匹配度
- 可研究方向推荐：只输出可研究方向，不输出绝对买卖建议
- 关注基金：观察中、已转持仓、已忽略，支持备注、取消关注、转为持仓
- 每日收益记录：最近 7 天、累计收益、平均日收益、最大盈利/亏损、连续盈利/亏损
- 移动端访问：窄屏自动单栏，按钮和输入框自适应
- API 驱动架构：Streamlit 通过 HTTP client 调用 `/api/*`，业务逻辑集中在 service/repository 层
- 真实基金数据 Provider：优先 Eastmoney，AKShare 可选，失败时可回退 mock 并明确 `is_real_data=false`
- 历史净值结构推导：有真实历史净值时自动补充近期高低点、均线偏移、短线高度等结构字段；不足时提示手动补充
- 跟踪指数 / 市场脉搏：为持仓基金解析对应跟踪指数或相关主题指数，展示盘中涨跌、更新时间和数据来源，并计算组合盘中参考估算
- T+1/T+2 短期倾向：启发式概率模型，仅作辅助参考
- 用户系统：`FUNDPILOT_AUTH_MODE=mock/real`，本地默认 mock，real 模式支持注册、密码 hash、user_id 数据隔离
- LLM 解释层：默认 disabled，可通过环境变量启用 mock/openai/deepseek/qwen 预留接口

## 本地启动

```powershell
cd E:\AIProjects\FundPilot
pip install -r requirements.txt
python -m uvicorn core.api.app:app --host 0.0.0.0 --port 8000
```

另开一个终端启动 UI：

```powershell
$env:FUNDPILOT_API_URL="http://127.0.0.1:8000"
python -m streamlit run app.py
```

常用 API 环境变量：

```powershell
$env:FUNDPILOT_MARKET_ALLOW_MOCK="true"   # 真实数据失败时允许 mock 结构
$env:FUNDPILOT_LLM_ENABLED="false"        # 默认关闭 LLM
$env:FUNDPILOT_LLM_PROVIDER="mock"        # mock/openai/deepseek/qwen
$env:FUNDPILOT_LLM_API_KEY=""             # 启用远端 provider 时再配置
$env:FUNDPILOT_AUTH_MODE="mock"           # mock/real，本地默认 mock，云端建议 real
```

也可以双击：

```text
start_fundpilot.bat
```

默认访问：

```text
http://localhost:8501
```

## 手机访问

电脑和手机连接同一个 WiFi 后：

1. 在电脑上运行 `ipconfig`
2. 找到当前 WiFi 的 IPv4 地址，例如 `192.168.1.8`
3. 启动 FundPilot
4. 在手机浏览器打开 `http://192.168.1.8:8501`

如果打不开，请检查 Windows 防火墙是否允许 Python/Streamlit 访问局域网。

## 云端部署

项目已包含：

- `Procfile`
- `runtime.txt`
- `requirements.txt`

云端建议部署两个服务：

- API 服务：`bash start_api.sh`
- Web 服务：`bash start.sh`

Web 服务通过 `FUNDPILOT_API_URL` 指向 API 服务域名。两个服务都监听平台提供的 `$PORT`，并绑定 `0.0.0.0`。

更多步骤见 [DEPLOYMENT.md](DEPLOYMENT.md)。

## 本地数据

主存储文件会自动创建：

- `data/fundpilot.db`：SQLite 主数据库，包含 users、sessions、funds、watchlist、fund_records、daily_returns、user_memory、user_profiles

旧 JSON store 仍保留给兼容测试和迁移辅助，但不再作为 v2.5 主存储路径。

免费云平台可能会在重启或重新部署后清空本地文件。正式版建议使用 SQLite 挂载盘、PostgreSQL 或托管数据库。

## 数据来源说明

当前 v3 版本数据来源：

- 用户手动录入
- 本地截图识别
- 用户每日收益记录
- 内置可研究方向库
- Eastmoney 公开基金数据接口
- AKShare 可选接口（仅在安装依赖时尝试）
- 基金跟踪指数映射：优先 provider 档案，失败时使用内置映射表；不确定的指数代码不会伪造

如果公开数据源失败，系统不会用假行情冒充真实行情。默认可回退 mock 结构并显示“模拟数据，仅供测试”；如果设置 `FUNDPILOT_MARKET_ALLOW_MOCK=false`，则 API 会返回数据获取失败。

## 跟踪指数 / 市场脉搏

左侧基金卡片会显示“跟踪指数、实时涨跌、更新时间、数据来源”。首页功能总览下方新增“市场脉搏”，展示组合实时估算涨跌幅、估算盈亏、上涨/下跌数量和更新时间。

组合估算公式：

```text
组合实时估算涨跌幅 = sum(持仓金额 * 跟踪指数涨跌幅) / sum(持仓金额)
组合实时估算盈亏 = 纳入估算的总持仓金额 * 组合实时估算涨跌幅 / 100
```

只有拿到真实实时指数涨跌的数据才会纳入估算；暂无跟踪指数、无实时数据、缺少持仓金额的基金会列入缺失项，不参与计算。跟踪指数涨跌是盘中参考，不等于基金最终净值，也不代表最终收益。

当前内置映射示例：

- `021580` / 华夏人工智能ETF联接D：`CS人工智`
- `006502` / 财通集成电路产业股票A：`半导体 / 集成电路相关指数`
- `270042` / 广发纳斯达克100ETF联接(QDII)A：`纳斯达克100`

如果暂时拿不到真实指数实时行情，界面会显示“暂无实时数据”，不会伪造涨跌幅。

## 自动获取基金数据

在“截图识别 / 手动添加”的确认区输入 6 位基金代码，点击“自动获取基金数据”。可获取字段包括基金名称、最新净值、估算涨跌幅、近 7/30/90 日和近 1 年表现等。默认只填空字段；勾选“允许覆盖当前输入”后才会覆盖公开字段。持仓金额、持有收益、持仓收益率等用户私有字段不会从上一只基金继承。

如果 provider 返回足够历史净值，系统会自动推导最近高点、最近低点、前一高低点、均线偏移、短线高度、是否创新高/回踩支撑等结构字段；历史不足时只提示“历史数据不足，需手动补充”，不会伪造趋势。

## 认证模式

本地个人使用默认：

```powershell
$env:FUNDPILOT_AUTH_MODE="mock"
```

云端多人内测建议：

```powershell
$env:FUNDPILOT_AUTH_MODE="real"
```

real 模式支持注册、邮箱/用户名登录，密码使用 PBKDF2 hash 存入 SQLite，不保存明文。所有 funds、watchlist、daily_returns、user_memory、user_profile 都按 `user_id` 读写隔离。SQLite 适合内测；正式公开上线建议迁移 PostgreSQL，并通过 HTTPS 部署。

## 测试

```powershell
python -m pytest
```

## 投资免责声明

本工具只做辅助分析和结构化记录，不构成投资建议，不保证预测准确，不承诺收益。所有“推荐”均为“可研究方向 / 可关注方向”，不代表具体投资动作。

## 后续计划

- 扩展更多行情源和缓存策略
- 完善基金档案中的跟踪指数自动识别
- 接入真实 LLM 解释层并增加审计
- PostgreSQL / 用户体系增强
- 增加 CSV / Excel 导出
