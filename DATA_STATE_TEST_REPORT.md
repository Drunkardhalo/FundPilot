# DATA_STATE_TEST_REPORT

## 当前数据流

```text
defaults.py DEFAULT_FUNDS
  -> make_default_pool()
  -> st.session_state.fund_pool

截图上传
  -> analyze_screenshot()
  -> st.session_state.screenshot_analysis
  -> AI识别结果确认区
  -> 用户人工确认
  -> merge_fund()
  -> st.session_state.fund_pool
  -> has_analysis_data()
  -> analyze_fund() / clear_analysis()
  -> apply_analysis()
  -> 基金池 UI / 趋势结果 UI

重置当前基金
  -> reset_current_runtime_state()
  -> reset_current_fund()
  -> 清空当前基金数据和分析结果

重置默认基金池
  -> reset_default_runtime_state()
  -> reset_default_pool()
  -> 恢复 defaults.py 三只基金
```

## session_state 关键字段

- `fund_pool`：唯一基金池数据源，保存默认基金、人工确认导入数据和分析结果。
- `selected_code`：当前选中的基金代码。
- `screenshot_analysis`：最近一次截图识别结果，只作为确认区输入来源，不直接写入基金池。
- `form_version`：表单 key 版本，导入或重置后递增，用于避免旧表单值残留。
- `edit_mode`：保留的编辑状态字段。
- `notice`：导入或重置后的提示消息。
- `fund_pool_schema_version`：session 数据结构版本，变更时重置旧 session 数据。

## 按钮状态影响

- `编辑持仓`
  - 设置 `edit_mode = True`
  - `form_version += 1`
  - 不修改 `fund_pool`

- `确认导入`
  - 读取确认区字段
  - 调用 `merge_fund()` 更新或新增基金
  - 如果净值和涨跌幅齐全，调用 `analyze_fund()` 并通过 `apply_analysis()` 写回趋势字段
  - 如果数据不足，调用 `clear_analysis()` 清除旧分析结果
  - 设置 `selected_code`
  - `form_version += 1`

- `重置当前基金数据`
  - 需要勾选 `确认清空当前基金数据`
  - 调用 `reset_current_runtime_state()`
  - 清空当前基金的持仓、净值、涨跌幅、结构字段和分析结果
  - 清空 `screenshot_analysis`
  - `form_version += 1`
  - 设置 `notice = 已重置当前基金`

- `重置为默认基金池`
  - 需要勾选 `确认恢复默认基金池`
  - 调用 `reset_default_runtime_state()`
  - 恢复 `DEFAULT_FUNDS` 三只默认基金
  - 删除用户额外添加基金
  - 清空 `screenshot_analysis`
  - 设置 `selected_code = 021580`
  - `form_version += 1`
  - 设置 `notice = 已恢复默认基金池`

## 已验证通过的场景

通过 `python -m pytest` 验证：

- 默认基金池不包含写死的 `10000`、`0.00%`、净值或持仓字段。
- AI 识别字段只存在于提取结果中，不会直接修改 `fund_pool`。
- 点击确认导入对应的 `merge_fund()` 流程会更新已存在基金。
- 缺少净值或涨跌幅时，`has_analysis_data()` 返回 false，并通过 `clear_analysis()` 清理旧趋势结果。
- 重置当前基金后，持仓金额、持有收益、收益率、净值、涨跌幅、结构字段、趋势评分、风险评分、建议操作均被清空。
- 重置默认基金池后，只保留 `defaults.py` 中三只基金，并删除额外基金。
- 编辑持仓和涨跌幅后，趋势分析可以重新计算并覆盖旧分析字段。
- Streamlit 页面脚本级渲染无异常，按钮包括 `编辑持仓`、`重置当前基金数据`、`重置为默认基金池`、`确认导入`。

## 仍需人工测试的场景

- 在浏览器里上传真实蚂蚁基金/支付宝截图，确认识别结果只进入确认区。
- 在确认区手动输入持仓金额 `400`、持有收益 `5.79`、持仓收益率 `0.32`，点击“确认导入”，观察左侧基金池立即刷新。
- 勾选二次确认后点击“重置当前基金数据”，确认 UI 中相关字段全部变为 `待确认`。
- 勾选二次确认后点击“重置为默认基金池”，确认只剩默认三只基金且没有旧截图、旧金额或旧分析结果残留。
- 在一次导入后再次编辑涨跌幅或持仓收益率，确认趋势评分、风险评分和建议操作会刷新。

## 本轮限制

- 未改 UI 样式。
- 未新增预测模型。
- 未接入真实行情 API。
