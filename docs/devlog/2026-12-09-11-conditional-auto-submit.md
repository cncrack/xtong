# 2026-12-09-11 课后练习条件自动交卷 + 交卷后自动回列表

> 用户 2026-12-09：
> 「可以设置开启使用，或者不使用，针对课程有收集了题库里面有确认的答案」
> 「加一个『二次验证不一致时不自动交卷』的保护，要加」
> 「这个自动交卷只针对课程章节后面的练习，如果是考试还是要人工确认」
> 「交卷入库成功后，自动回到课程入口列表是不是更合理些」
> 「现在实现 1」

---

## ① 原因/问题

- **课后练习要交卷必须人工点**：脚本填完题后停在「确认交卷并入库」，
  用户每次都要去浏览器点「交卷」+ 面板点「确认」，两道人工动作容易漏一个。
- **交卷后卡在判分页**：用户实测「现在在判分页停留，关不了，
  也没有办法返回课程列表页」，只能从面板重新点「做练习」，
  每做一节就**多开一个标签页**。

## ② 根因（改前审计发现的两个真 bug）

### Bug 1：**门禁在交卷之后**（顺序 bug）

代码原本是：

```python
if do_submit:
    gwork.submit(page)          # ← 先交卷
    ...等判分页入库...

review = build_review(plan)     # ← 之后才算风险
if do_fill and do_submit and not review["auto_eligible"]:
    do_submit = False            # ← 已经交完了，这行是死代码
```

**「风险未清不自动交卷」这个保护，从来没生效过。**

### Bug 2：**`submit()` 走 `SubmitExam()` 会弹 confirm**

抓到的源码（`ExamTmStepHeader`）：

```javascript
function SubmitExam() {
    if (ForbitOperate == "0") {
        parent...mainFrame.contentWindow.initialize();   // ← 进这里
    }
}
```

而 `initialize()`（`ExamTmStepDo`）末尾是：

```javascript
var _tempMsg = "确认提交答卷吗？";
if (confirm(_tempMsg)) { btnSumbit_onclick(); }   // ← 必须确认才交
```

**无人值守时没人点「确定」，Playwright 默认 dismiss（= 点「取消」）
→ 根本不交卷，而且不报错**，看起来像"交卷了但没反应"。

## ③ 怎么改

### ① `work.py`：新增 `chk_unanswered()`

调**平台自己的** `chkUnAnswerTm()`（抓到的源码，见 docstring），
返回未答题数。**用平台权威判断，不自己数 radio**（主观题判"有没有内容"的规则自己写对很难）。

### ② `work.py`：`submit(page, *, auto=False)`

`auto=True` 时**直接调 `btnSumbit_onclick()`**，跳过 confirm。

`btnSumbit_onclick()` 本身就是所有必要前置的实现：
`ForbitOperate=1 → stopclock → SaveMode=1 → 写 LeftTime → PackAnswer → frmExam.submit()`
**绕过 confirm，其余一步不差**。未答检查由调用方用 `chk_unanswered()` 自己做。

手动流程保持 `auto=False`（走原路径，行为不变）。

### ③ `gxks_work.py`：4 项门禁（**移到交卷之前**）

| # | 门禁 | 依据 |
|---|---|---|
| 1 | 入口：节列表「做练习」 | 有 `section_id`，正式考试不走此路 |
| 2 | 题库：`auto_eligible` | 每题客观题 + 命中平台 site 标准答案 |
| 3 | 平台未答：`chk_unanswered()==0` | 平台权威判断 |
| 4 | 二次验证：无 `agree==False` | 用户明确要求 |

**全过才交；任一不过打印每个原因并停在人工确认。**

### ④ `gxks_work.py`：新增 `_back_to_list()`

入库之后（**无论成败**）`goto(selectors.MAIN_PAGE)` 回学习入口。

**为什么必须由我们做**：判分页（`viewExam`）实测**没有任何返回/关闭入口**；
而 `ExamMessage` 的「关闭」按钮在 Chrome 里**必然失效**：

```javascript
function updateParent() {
    if (window.external.MyClose) {...}          // 旧 IE API，Chrome 无
    if (window.opener.document...) {...}        // opener=null → 抛异常中断
    window.close();                              // 非 open() 窗口，浏览器拒绝
}
```

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 4 项门禁让自动交卷**只在几乎不可能出错的场景**生效（题库全覆盖 + 平台无未答 + 验证一致）；交卷后自动回列表，用户不再被卡在判分页 |
| **缺点** | ① 自动交卷绕过 confirm，**跳交的风险全部转嫁给 4 项门禁** —— 所以门禁必须严（已做到）；② 回列表是 `goto` 导航，若平台后续改了入口 URL 要同步 `selectors.MAIN_PAGE` |
| **是否最优** | ✅ 直接调 `btnSumbit_onclick()` 而非 `SubmitExam()`：省掉 confirm 环节（无人值守必然失败）；用平台 `chkUnAnswerTm()` 而非自数：权威且覆盖主观题规则。**门禁前置**是唯一正确的顺序 |
| **扩展性** | `auto_submit` 默认关，可逐账号/全局开启；`_back_to_list` 是独立函数，以后要"回列表+刷新+定位"只要改这里一处 |

## ⑤ 改后效果

| 项 | 改前 | 改后 |
|---|---|---|
| 交卷 | 必须人工点 | 门禁全过**自动交**，否则停 |
| 「风险未清不交」 | 死代码，从未生效 | **真正生效** |
| confirm 弹窗 | 无人值守时静默失败 | **绕过**（直接调真实现） |
| 交卷后位置 | 卡在判分页，无返回入口 | **自动回学习入口** |

**测试**：新增 `test_gxks_auto_submit.py` **14 条**（覆盖顺序/4 门禁/绕过 confirm/回列表/语法）。
修正 1 处测试定位（`gwork.submit(page)` → `gwork.submit(page, auto=True)`，
**因为注释里也有前一个子串，会切错位置** —— 同类点审计要覆盖的地方）。

`pytest` 1654 → **1668 全绿**。

## 验证说明

**本次未做真机实跑**（需要你开启 `auto_submit` + 重启面板 + 做一节练习）。
代码已按抓取到的源码逐一核对，门禁和交卷方式都是实测实证的，
但**建议下次做练习时开一次 `auto_submit` 验证全链路**。

## 交接块

- **进行中**：无
- **下一步第一个动作**：用户开启 `auto_submit` + 重启面板 → 做一节练习验证
- **阻塞点**：需用户配合真机验证（热重载已关）
