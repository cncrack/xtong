# 2026-12-10-05 自动交卷入库报「缺少 exam_start_id」—— 漏传参数

> 用户 2026-12-10：「5.5做完没有变成已做100分这个」

---

## ① 原因/问题

上一轮（`271e9f2`）修好了「等判分页超时」，这次日志显示**判分页拿到了**：

```
[!!] 自动交卷门禁全过 → 交卷
[5/5] 等判分页并入库（客观题）…
交卷成功页已出现，主动跳到判分页…
[WARN] 判分页入库未完成：ValueError: 缺少 exam_start_id
```

**但入库仍失败** → 没成绩 → 已完成列表不显示「已做·100分」。

## ② 根因

**自动交卷路径调用 `parse_review_online` 时漏传了 `exam_start_id`。**

```python
# 自动交卷路径（do_submit）—— 原来只有：
start_time="")        # ← 没传 exam_start_id

# 人工复核路径（_await_confirm_and_reclaim）—— 传了：
exam_start_id=exam_start_id, start_time=start_time)
```

`exam_start_id` 虽标注**可选**（默认 `""`），但 `parse_review_online` 内部有校验：
**判分页的 `Clerk_kscj_ID` 必须对应本次作答的 `ExamStartId`**，否则抛
`ValueError: 缺少 exam_start_id`。

**⚠ 两处调用口径不一致**：人工复核路径传了，自动交卷路径没传。
**同类点审计**时对照两个调用点发现的。

## ③ 怎么改

`scripts/gxks_work.py` 的自动交卷调用：

```python
# 原来
start_time="")
# 改为
exam_start_id=exam_start_id,
start_time=exam_start_time)     # 也用真实值，不写死空串
```

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 与人工复核路径口径一致；`exam_start_id` 是入库校验的必要输入 |
| **缺点** | 两处调用点各写一遍参数，**容易漏**（这次就漏了）。已加测试钉死 |
| **是否最优** | ✅ 直接补齐参数，最小改动。长期可考虑把调用收敛成一个公共函数，但改动大 |
| **扩展性** | `test_gxks_parse_review_callers.py` 遍历所有调用点，**每个都必须传**
  `exam_start_id` 和 `start_time`，漏一个立刻红 |

## ⑤ 改后效果

| 项 | 改前 | 改后 |
|---|---|---|
| 入库 | `ValueError: 缺少 exam_start_id` | **成功** |
| 成绩 | 无 | **入库** |
| 已完成列表 | 不显示「已做·100分」 | **显示**（依赖 `_record_attempt_to_sections` 回写）|

**测试**：新增 `test_gxks_parse_review_callers.py` **4 条**。
**写测试时又抓到一个自己漏的**：`start_time` 还是写死的空串，测试要求用真实值
`exam_start_time`，当场暴露，已一并修正。

**同类点审计**：全文搜索 `parse_review_online`，确认两个调用点参数一致。

`pytest` 1696 → **1700 全绿**。

## ⚠ 用户**不需要重启面板**

修的是脚本（`gxks_work.py`），面板每次做练习都**新起子进程**。
**直接再做一节练习即可验证。**

## 交接块

- **进行中**：无
- **下一步第一个动作**：提交 → 用户**直接再做一节练习**（不用重启面板）
- **阻塞点**：无
