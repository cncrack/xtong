# 2026-12-09-09 已完成区补回「做练习」按钮 + 列宽改 fixed

> 用户 2026-12-09 截图 + 原话：
> 「已完成区里面的做练习按钮没有了，看不到了，那我怎么做练习呢」
> 「各列之间的宽度要调整为合适的宽度」「各列有些隔太远了，不合理，也不美观」
> 「节的列太宽，节与学时之间距离隔得太宽了」

---

## ① 原因/问题

上一轮（`811d413`）把待学/已完成改成上下排列后，出现三个新问题：

| # | 问题 | 证据（用户截图）|
|---|---|---|
| 1 | **已完成区「做练习」按钮消失** | 只有 `[已做·100分]` / `[可做]` 标签 |
| 2 | **节的列太宽**，右侧大片空白 | 节名 8~20 字符却占约 75% 宽 |
| 3 | **学时与练习挤在最右边**，两列太窄 | 两列共占约 20% |

## ② 根因

### 问题 1：按钮在「操作」列里，而我把操作列删了

```javascript
const workBtn = row.practice_ready ? '<button onclick="doWork(this)">做练习</button>' : "";
const ops = (workBtn + " " + studyBtn).trim();
...
(withState ? "<td>" + ops + "</td>" : "")   // ← 按钮在操作列
```

**上一轮我判断「已完成区的操作列永远是—、白占宽」就删了它 —— 但按钮就在里面。**
**这是我引入的回归。**

### 问题 2/3：`table-layout:auto` + 一条隐藏的 `:last-child{width:1%}`

```css
L544: details.blk>.body table{table-layout:auto}        /* 浏览器把余量全给最长的节名列 */
L549: details.blk>.body table td:last-child{width:1%; white-space:nowrap}
```

**`auto` 让节名列吸走全部余量**（这正是用户说的「节与学时之间隔得太宽」）。

**而且 L549 那条 `:last-child{width:1%}` 会覆盖我任何列宽声明** ——
我第一版把列宽规则写在文件后另一处，**被它吃掉，等于没写**（与 12-09 上午
`min-width:520px` 的覆盖问题**是同一类错误**）。

## ③ 怎么改

### ① `practiceCell(row, withState)`：已完成区把按钮嵌进练习列

```javascript
const workBtnHtml = row.practice_ready ? '<button onclick="doWork(this)">做练习</button>' : "";
const tail = (!withState && workBtnHtml) ? " " + workBtnHtml : "";
// 已完成区（withState=false）：练习列 = [已做·100分] [做练习]
// 待学区（withState=true）：练习列 = [可做]，按钮仍在操作列（那里还有「学这节」）
```

### ② 统一 `table-layout:fixed`（L544 的 auto 也改掉）

**两处 `table-layout` 声明会打架，统一成一处 `fixed`。**

### ③ 列宽：放在 `:last-child{width:1%}` **之后**

| 区 | 列数 | 列宽 |
|---|---|---|
| 待学 | 5 | 节 30% / 学时 15% / 状态 13% / 练习 20% / 操作 22% |
| 已完成 | 3 | 节 38% / 学时 20% / **练习 42%**（含按钮）|

**关键**：练习列用 `!important` 压过 `:last-child{width:1%}`。

**节名过长用 `ellipsis` 截断**，不撑破固定列宽。

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 按钮回来；列宽由我控制不再由浏览器分配；节名不再吃掉全部余量 |
| **缺点** | 节名过长会显示省略号（但 hover 有完整 title）；用了一处 `!important`（为压过历史遗留的 `:last-child{width:1%}`）|
| **是否最优** | ✅ `fixed` 是唯一能真正控制列宽的方式；`auto` 下无论怎么调百分比都会被内容撑 |
| **扩展性** | 列宽集中在一处、按两区分开；以后加列只需加一条 `nth-child` 规则 |

## ⑤ 改后效果

| 项 | 改前 | 改后 |
|---|---|---|
| 已完成区做练习按钮 | **没有** | **有**（在练习列）|
| 节名列 | 约 75%（吸走余量）| **38%**（待学 30%）|
| 学时列 | ~10% | **20%**（待学 15%）|
| 练习列 | ~10%（挤）| **42%**（待学 20%）|
| `table-layout` 声明 | 2 处冲突（auto + fixed）| **1 处 fixed** |

### 连带修好的测试（4 处引用旧签名/旧文案）

`practiceCell` 签名从 `(row)` 变 `(row, withState)`，有 4 个测试用字符串切分定位函数，
全部失效：
- `test_gxks_partial_cache_and_locked.py`（2 处）
- `test_gxks_online_import.py`（1 处）
- `test_gxks_attempt_record.py`（1 处，返回值多了 `+ tail`）

**教训**：改函数签名时，**要 grep 测试里的字符串定位**（`split("function xxx(")`）。

**测试**：`test_gxks_sections_scroll_ui.py` +5 条（共 24）。
**反向验证**：去掉练习列按钮 → 测试立即失败。

`pytest` 1644 → **1649 全绿**。

## 交接块

- **进行中**：无
- **下一步第一个动作**：用户 **Ctrl+F5 强刷**，确认按钮回来 + 列宽合理
- **阻塞点**：无
