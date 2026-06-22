# DATA_FLOW_REPORT

## 当前数据流排查

### 1. 基金池数据来源

基金池由 `app.py` 中的 `st.session_state.fund_pool` 保存。初始化数据来自 `fund_trend/defaults.py` 的 `DEFAULT_FUNDS`。

### 2. 默认 10000 元来源

上一版问题来自 `fund_trend/defaults.py`：三只默认基金都写死了 `holding_amount: 10000.0`，同时写入了 `holding_profit: 0.0` 和 `holding_return: 0.0`。

此外，旧版 `app.py` 在基金池卡片和统计表中使用 `fund.get("holding_amount", 0)`、`fund.get("holding_return", 0)`，导致即使字段缺失也会显示 `0`，无法表达“待确认”。

### 3. 截图识别结果保存位置

截图识别结果保存在 `st.session_state.screenshot_analysis`。上一版只把 OCR/图像结构结果用于表单默认值，没有建立“识别结果确认区”，也没有保证识别结果经过确认后再写入基金池。

### 4. 基金池 UI 使用的数据源

左侧基金池 UI 和下方统计表都读取 `st.session_state.fund_pool`。旧版 UI 使用默认值兜底，导致 mock 金额和 0 收益率持续显示。

### 5. 重置按钮位置

旧版“重置为默认基金池”位于 `app.py` 的 `fund_pool_panel()`，逻辑是重新赋值 `DEFAULT_FUNDS`。由于 `DEFAULT_FUNDS` 自身包含 10000 和 0，所以重置后仍显示 mock 数据。旧版没有“重置当前基金数据”的有效清空逻辑，也没有二次确认。

## 数据流问题总结

- 默认数据源混入 mock 持仓金额，导致基金池默认显示错误。
- UI 展示层用 `0` 兜底，掩盖了字段未确认状态。
- OCR/截图识别结果没有独立确认步骤，数据流不清晰。
- 表单使用数值输入，空值容易被转成 `0` 或默认值。
- 重置按钮重新加载了带 mock 数据的默认池，所以看起来无效。

## 修复后的数据流

```text
默认基金池
  -> 仅包含名称 / 代码 / 主题方向 / 主题热度

上传截图
  -> st.session_state.screenshot_analysis
  -> AI识别结果确认区
  -> 用户人工校正
  -> 点击确认导入
  -> merge_fund 写入 st.session_state.fund_pool
  -> 若必要字段齐全则计算趋势分析
  -> apply_analysis 写回趋势评分 / 风险评分 / 建议操作
  -> 基金池 UI 刷新

重置当前基金
  -> reset_current_fund 清空当前基金持仓 / 净值 / 分析结果

重置默认基金池
  -> reset_default_pool 恢复默认三只基金并删除额外基金
```

