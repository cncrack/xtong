# 2026-12-10-02 面板开关「保存后没生效」—— 加配置键漏了 save()/load() 分支

> 用户 2026-12-10：「设置好了，选一节，没有自动提交呀」

---

## ① 原因/问题

用户在面板设置里勾了「自动交卷」、点了保存，**提示已保存**，
但做练习时**没有自动交卷**（日志里既没有「门禁全过」也没有「已跳过」——
脚本根本没走到交卷那步，`do_submit` 是 False）。

## ② 根因

**加配置键要改四处，我改了三处，漏了 `save()` 和 `load()` 的分支。**

`gxks_panel_settings.py` 的结构是「**键名 + 三处显式分支**」：

| 位置 | 作用 | 我改了 |
|---|---|---|
| `DEFAULTS` | 定义键与默认值 | ✅ |
| `save()` 的 `if "xxx" in items: _write(...)` | **写进 DB** | ❌ **漏** |
| `load()` 的 `elif name == "xxx": out[name] = 转换` | **读出来并转换** | ❌ **漏** |
| `app.py` 保存接口白名单 | 放行前端提交 | ✅ |

**漏掉 save() 的后果**：前端提交了、白名单放行了，但 `save()` 里没有
写入分支 → **DB 里根本没写**，`save()` 回包走 `load()`，值还是默认。

**漏掉 load() 的后果**：即使 save 写进去了，`load()` 读到字符串 "true"
却没有转换分支 → `out[name]` 保持 `DEFAULTS` 里的 `False`。

**两层都漏**，所以表现是：**「保存说成功、开关还是关的」**。

## ③ 怎么改

`src/xxt/store/gxks_panel_settings.py`：

- `save()` 里加：
  ```python
  if "auto_submit" in items:
      _write(conn, PREFIX + "auto_submit",
             "true" if items["auto_submit"] else "false")
  ```
- `load()` 里加（与 `reload` 同规则）：
  ```python
  elif name == "auto_submit":
      out[name] = raw.strip().lower() in ("1", "true", "yes", "on")
  ```

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 与现有 6 个键的处理方式完全一致，不引入新机制 |
| **缺点** | **每加一个键都要改四处，散落多处** —— 这是这套设计的根本问题，光修这一次没用 |
| **是否最优** | ⚠ **长期看不是最优**。改成「按 DEFAULTS 类型自动生成分支」能根治，但改动大。**本次先用显式分支 + 测试钉死**（最小改动、风险可控）|
| **扩展性** | 已加**机制**：`test_gxks_panel_settings_branches.py` 遍历 `DEFAULTS`，
  逐个检查 **save() 和 load() 都必须有分支**，漏一个立刻红。**以后不会再漏** |

## ⑤ 改后效果（实测）

```
save(auto_submit=True)  → DB 写入 panel.auto_submit='true' → load 读到 True ✅
save(auto_submit=False) → 能改回去，load 读到 False ✅
```

**测试**：
- 新增 `test_gxks_panel_settings_branches.py` **5 条**：
  - `test_every_default_has_save_branch`（钉死：DEFAULTS 每个键在 save() 有分支）
  - `test_every_default_has_load_branch`（钉死：load() 同理）
  - `test_save_allowlist_matches_defaults`（白名单与 DEFAULTS 一一对应）
  - `test_auto_submit_branch_writes_bool`
  - `test_save_roundtrip_auto_submit`（端到端真实读写）
- **反向验证**：删掉 save 分支 / 删掉 load 分支 → 对应测试均立即失败 ✅

**写测试时踩的坑（如实记录）**：
1. 第一版用 `{`/`}` 计数取函数体 —— **Python 用缩进不用括号**，写法无效，4 条全红。改回 AST。
2. `DEFAULTS` 带类型注解，在 AST 里是 **`AnnAssign`** 不是 `Assign`，只认 Assign 找不到。

`pytest` 1678 → **1683 全绿**。

## ⚠ 用户需要重启面板

**本次修复的是面板进程加载的代码**，面板 00:49 启动时还没有这两个分支。
**必须重启面板**，否则保存接口仍是旧逻辑、照样写不进 DB。

## 交接块

- **进行中**：无
- **下一步第一个动作**：提交 → **用户重启面板** → 再勾开关保存 → 做一节练习验证
- **阻塞点**：需重启面板（热重载已关）
