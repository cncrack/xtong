# 2026-12-10-04 自动交卷后停在交卷页很久 + 已完成列表不更新

> 用户 2026-12-10：「自动提交后停留在交卷页面很久，现在回到课程列表，
> 但在已完成列表中没有更新当前节的相关信息，已做100分这个没有实现」

---

## ① 原因/问题

自动交卷**成功了**（日志 `"submitted": true`），但：

1. **等判分页等很久**（直到超时报错）
2. **没有入库** → 没有成绩数据 → 已完成列表不显示「已做·100分」

## ② 根因

**`wait_graded()` 只认 `viewExam.aspx`，但平台交卷后实际停在 `ExamMessage.aspx`，
不会自动跳。**

日志证据：

```
[!!] 自动交卷门禁全过 → 交卷
[5/5] 等判分页并入库（客观题）…
[WARN] 判分页入库未完成：交卷后没等到判分页（viewExam.aspx）
```

代码（`work.py`）：

```python
if _REVIEW_URL_RE.search(url):   # 只认 viewExam.aspx
    return {...}
```

**平台真实行为**（2026-12-09 抓源码实证）：交卷后跳到
`ExamMessage.aspx?Tk_Cl_Id=...&Clerk_Kscj_Id=...`（**交卷成功页**），
**停在那里不自动跳**。只有用户点「查看答卷」按钮才会跳到
`viewExam.aspx?ExamID=<Tk_Cl_Id>&Clerk_kscj_ID=<Clerk_Kscj_Id>`。

**⚠ 这是同类坑的重演**：`gxks_work.py` 的 `_find_review` **早就处理了 ExamMessage**
（2026-11-28 修的，注释里写得很清楚）。但 `wait_graded` **没跟上** ——
**两处口径不一致**。这正是 AGENTS「同类点审计」要抓的情况，我审计时才发现。

## ③ 怎么改

`src/xxt/adapters/gxks/work.py` 的 `wait_graded()`：

新增分支 —— 检测到 `ExamMessage.aspx` 时，**主动导航到判分页**：

```python
if "ExamMessage.aspx" in url:
    m_id = re.search(r"[?&]Tk_Cl_Id=(\d+)", url)
    m_clerk = re.search(r"[?&]Clerk_Kscj_Id=(\d+)", url)
    if m_id and m_clerk:
        base = url.split("ExamMessage.aspx")[0]
        view_url = base + "viewExam.aspx?ExamID=" + m_id.group(1) \
                   + "&Clerk_kscj_ID=" + m_clerk.group(1)
        page.goto(view_url, wait_until="domcontentloaded", timeout=20_000)
        continue
```

**拼法与 `_find_review` 完全一致**（不写第二套）。

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 交卷后立刻拿到判分页 → 能入库 → 列表显示「已做·100分」；不再空等超时 |
| **缺点** | 主动 `goto` 会**打断用户正在看的交卷成功页**。但自动交卷模式下
  用户本来就不在看这个页面，且判分页是后续入库的必要前提 —— 值得 |
| **是否最优** | ✅ 认两个 URL + 主动跳，是**唯一**能让自动交卷真正闭环的做法。
  不跳就只能等用户手动点，自动交卷就没意义了 |
| **扩展性** | `wait_graded` 是**公共函数**，do_submit 与人工复核两条路径都用它 ——
  **修一处，两处都受益**。已加测试确认两处都在调用 |

## ⑤ 改后效果

| 项 | 改前 | 改后 |
|---|---|---|
| 等判分页 | 空等 60s 超时报错 | 检测到交卷成功页后**立即主动跳** |
| 入库 | 失败，无成绩 | **成功**，成绩入库 |
| 已完成列表 | 不更新 | **显示「已做·100分」**（依赖 `_record_attempt_to_sections` 回写）|

**测试**：新增 `test_gxks_wait_graded_exammessage.py` **7 条**（认两个 URL/主动导航/
URL 拼法/与 `_find_review` 一致/两处调用者）。
**反向验证**：删掉 ExamMessage 分支 → 测试立即失败 ✅

**同类点审计**：全文搜索 `viewExam`/`ExamMessage`，确认 `wait_graded` 与
`_find_review` 口径一致，无第二套拼法。

`pytest` 1689 → **1696 全绿**。

## ⚠ 用户**不需要重启面板**

修的是 `gxks_work.py`/`work.py`（脚本与适配层），面板每次做练习都**新起子进程**。
**直接再做一节练习即可验证。**

## 交接块

- **进行中**：无
- **下一步第一个动作**：提交 → 用户**直接再做一节练习**（不用重启面板）
- **阻塞点**：无
