# 2026-12-09-02 事故：插错函数导致学习进度空白（并补上「作用域」测试）

> 用户 2026-12-09 截图：「学习进度里面怎么啥都没有了，这是出什么问题，问题在哪里」
> 这是我在上一条（`34d3b2f`）里亲手造成的回归。

---

## ① 原因/问题

用户强刷面板后，**「学习进度」整块空白**（只剩标题和「刷新节列表」按钮）。

## ② 根因

**我把「滚动保持 + 定位」代码插错了函数。**

我用的插入锚点是这段字符串：

```python
html += "</div>";
  box.innerHTML = html;
}
```

**这串在文件里出现多次** —— `renderAi()` 结尾也是同样写法。
`replace(..., 1)` 替换了**第一个匹配**，于是：

| 位置 | 后果 |
|---|---|
| `renderAi()`（AI 配置页）| 被塞进引用 `rows` 的代码 → `ReferenceError` → 整个 `load()` 链断 |
| `renderSections()` | **没拿到滚动逻辑** |

**连带损伤**：删除误插块时，把 `renderAi` 自己的 `box.innerHTML = html;`
一起吃掉了 —— AI 配置页也会空白。

**一句话：用短字符串当锚点跨函数插入，是这次事故的直接原因。**

## ③ 怎么改

### 修复

1. 删掉 `renderAi` 里的误插块
2. **补回** `renderAi` 的 `box.innerHTML = html;`（加注释说明它为何曾缺失）
3. 用**函数边界**（`function renderSections(state) {` 到下一个顶层声明）
   精确插入滚动逻辑

### 关键：补上能抓这类错误的测试（原测试全绿却没抓到）

原有 `test_gxks_sections_scroll_ui.py` 只检查「字符串存在」，
**不检查「字符串在哪个函数里」** —— 这就是为什么 10 条测试全过、
页面却是空的。

新增 5 条作用域测试：

| 测试 | 抓什么 |
|---|---|
| `test_scroll_code_is_inside_render_sections` | 滚动逻辑必须在 renderSections |
| `test_scroll_code_not_in_render_ai` | renderAi 不许被污染（它引用 rows 会炸）|
| `test_no_function_except_render_sections_has_scroll_logic` | 扫全部顶层函数 |
| `test_render_ai_still_writes_html` | renderAi 必须有 `box.innerHTML = html;` |
| `test_render_sections_writes_html_once` | 且 renderSections 里只该有 1 次 |

### 测试工具本身也踩了两次

1. 「函数边界」第一版只找 `\nfunction ` / `\nasync function ` →
   跨到了函数后面的**全局变量区**，把 `let SEC_SCROLL_ANCHOR`
   算进 `reloginSession` 体内 → 误报污染
   （修法：边界也认 `\nlet ` / `\nconst ` / `\nvar ` / `\n// ---`）
2. 找 `function X(` 会命中 `async function X(` 里的子串（偏移 6）→
   边界算错（修法：先找 `async function`，找不到再找 `function`）

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 代码回到正确位置；补的作用域测试能真正抓到「插错函数」这类问题 |
| **缺点** | 函数边界靠正则解析，不是真 AST —— **可能仍有边界情况**；更彻底的做法是用 `esprima`/`acorn` 解析 JS AST，但项目无 Node 依赖，代价过大 |
| **是否最优** | 在当前约束下（纯 Python 测试、不改技术栈）是最优；正则版已覆盖本文件的实际写法（顶层声明只有 function/let/const/var/分隔线）|
| **扩展性** | 新增函数自动被扫到，不用维护白名单 |

## ⑤ 改后效果

| 项 | 改前 | 改后 |
|---|---|---|
| 学习进度 | **整块空白** | 正常显示 |
| AI 配置页 | 空白（`box.innerHTML` 被删）| 正常 |
| 滚动保持 + 定位 | 代码在错函数里，**完全没生效** | ✅ 生效 |
| 测试能否抓到「插错函数」| ❌ 10 条全绿却页面空白 | ✅ 5 条作用域测试 |

`pytest` 1609 → **1614 全绿**。

## 我的错（明确记录）

- 用短字符串当插入锚点，**没先确认它在文件里唯一**
- 删除误插块时**没检查连带损伤**（`box.innerHTML` 被吃）
- 改完后**只跑测试就交付**，而测试抓不到这类问题 → 你强刷后才看到空白

**教训写成规则**：跨函数插入必须用函数边界定位；删除代码块后要检查
「原函数是否还完整」（我这次是靠 `test_render_ai_still_writes_html` 强制约束的）。

## 交接块

- **进行中**：无
- **下一步第一个动作**：用户 Ctrl+F5 强刷，确认学习进度恢复 + 两处 UI
- **阻塞点**：无
