# 2026-12-11-01 `/api/state` 与 `/api/panel/settings` 的 auto_submit 不一致

> 2026-12-11 开工补审查时发现（不是在用户报障后才查的）

---

## ① 原因/问题

同一个开关，两个接口给出**相反**的值（实测）：

```
/api/state          -> auto_submit = False   ❌
/api/panel/settings -> auto_submit = True    ✅
```

前端 L3474 用 `state.auto_submit` 显示「本次作答 · 自动交卷：开/关」，
**于是实际开着、界面却显示「关」**。
用户 2026-12-10 的截图正是这样（「本次作答 … 自动交卷：关」而实际已开）。

## ② 根因

`app.py` 里 `/api/state` 的返回直接写：

```python
"auto_submit": bool(settings.raw.get("gxks", {}).get("auto_submit", False)),
```

**只读 toml，不读 DB** —— 而面板开关保存的是 **DB**（`panel.auto_submit`），
且 `settings.toml` 里**根本没有 `[gxks]` 段**，所以永远返回 `False`。

**这是「读的和写的不是同一处」** —— 与 2026-11-07 那个
「前端提交了但白名单没放行 → 改了没效果」同源，只是这次堵在读侧。

**更严重的是：`auto_submit` 是本文件里唯一例外。**
其它配置项（`_concurrency_limit` / `_start_jitter` / `_sections_per_run`）
**全都**是「`gxks_panel_settings.load(_db_path(settings))` + 异常回落默认值」，
只有 `auto_submit` 直接摸 `settings.raw`。

## ③ 怎么改

`src/xxt/panel_gxks/app.py`：

1. 新增 `_auto_submit(settings)` 辅助函数，**照其它配置项同一套口径**写：
   - DB 优先（`gxks_panel_settings.load(_db_path(settings))`）
   - DB 没配时回落 toml（与 `gxks_work.py` 的优先级一致）
   - 异常回落 `False`（**fail-safe：宁可不自动交卷，也不误交**）
2. `/api/state` 改为 `"auto_submit": _auto_submit(settings)`

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 两个接口同源；界面显示与实际一致；`auto_submit` 不再是本文件唯一例外 |
| **缺点** | `/api/state` 被 4 秒轮询，多一次 SQLite 读（实测 <1ms，且该模式已被其它 3 个配置项采用）|
| **是否最优** | ✅ 复用现有 `gxks_panel_settings` + `_db_path`，**不引入第二套读法**；比「把开关改成写 toml」更好（DB 是面板设置的既有载体）|
| **扩展性** | 以后加配置项，`/api/state` 与 `/api/panel/settings` 天然一致；已有测试钉死 |

## ⑤ 改后效果（实测）

```python
_auto_submit(settings)        -> True
DB 里 panel.auto_submit       -> True
一致：True  ✅
```

**测试**：新增 `test_gxks_state_auto_submit_consistent.py` **7 条**：
- `/api/state` 不许再直接读 toml
- 必须走 `_auto_submit(settings)`
- 辅助函数必须 DB 优先 + 回落 toml + 异常 fail-safe
- 口径必须与 `_concurrency_limit` 等 3 个函数一致

**反向验证**：改回旧写法 → 测试立即失败 ✅

**写测试时踩的坑**：第一版只排除 `#` 注释行，**没排除 docstring** ——
而 `_auto_submit()` 的 docstring 里为了记录「原来是这么写、为什么错」**引用**了旧代码，
导致测试误报「仍有旧写法」。改用三引号状态机跳过 docstring 才对。
**教训：凡是「扫代码找禁止模式」的测试，必须同时排除注释和 docstring。**

`pytest` 1704 → **1711 全绿**。

## ⚠ 需要重启面板

改的是 `app.py`（面板进程代码），热重载已关 → **必须重启面板**才生效。

## 交接块

- **进行中**：无
- **下一步第一个动作**：提交 → 用户重启面板 → 做练习验证自动交卷
- **阻塞点**：无
