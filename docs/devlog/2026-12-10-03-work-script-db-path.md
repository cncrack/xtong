# 2026-12-10-03 面板开关还是不生效 —— 脚本调用了别处的私有函数

> 用户 2026-12-10：「还是不能自动交卷，不起作用」

---

## ① 原因/问题

上一轮（`2f4693f`）补了 `save()`/`load()` 的 `auto_submit` 分支，用户重启面板、
重新勾开关保存后，**做练习仍然不自动交卷**。

## ② 根因

**脚本里调用了 `app.py` 的私有函数 `_db_path`，而它在这个文件里不存在。**

我上一轮加的读 DB 代码：

```python
try:
    from xxt.store import gxks_panel_settings as _gps
    _db_auto = _gps.load(_db_path(settings)).get("auto_submit")   # ← _db_path 没定义
except Exception:                                                  # ← 被静默吞掉
    _db_auto = None
```

`_db_path` 是 **`app.py`** 里的函数，`gxks_work.py` **既没定义也没导入**。
一执行就 `NameError`，被 `except Exception: pass` **静默吞掉** →
`_db_auto = None` → **面板存的开关永远读不到，静默回落到 toml（默认 False）**。

**证据链**（逐步排查得出）：
1. 面板启动时间 1:11:34 > 提交时间 1:10:07 → 面板跑的是新代码
2. DB 里 `panel.auto_submit = 'true'` → 保存是成功的
3. 运行日志 `"submitted": false` + `[5/6] 等你核对并交卷` → `do_submit=False`
4. 直接调 `load()` 返回 `True` → 存储层没问题
5. 只剩脚本读侧 → 查代码发现 `_db_path` 未定义

**这是本项目第 N 次「静默吞错导致改了没效果」**，`except: pass` 是惯犯。

## ③ 怎么改

`scripts/gxks_work.py`：

1. **用本文件已有的 `settings.data_dir` 构造 db 路径**（与面板同一个库，
   不依赖别的模块的私有函数）
2. **失败时打印警告**，不再静默吞错（诊断脚本三原则：留痕迹）
3. **except 分支里必须给 `_db_auto` 赋 `None`** —— 第一版修复时漏了，
   后面 `if _db_auto is not None:` 会抛 `NameError`，**被测试抓到**

## ④ 为什么这样改（四问）

| 问 | 答 |
|---|---|
| **优点** | 用本文件已有的路径构造方式，不跨模块依赖；失败有日志可查 |
| **缺点** | db 文件名 `gxks_questions.db` 在两处（app.py 的 `_db_path` 与脚本）各写一遍，**存在不一致风险** |
| **是否最优** | ⚠ 长期最优做法是把 db 路径收敛到一个公共函数。本次先用最小改动（脚本侧直接构造）+ 测试钉死，避免大改 |
| **扩展性** | 测试 `test_gxks_work_panel_switch_read.py` 6 条，钉死「不许调用别处私有函数」「失败必须留痕」「结构完整」|

## ⑤ 改后效果（实测）

```
脚本读到的 _db_auto = True
-> do_submit = True ✅
```

**测试**：新增 `test_gxks_work_panel_switch_read.py` **6 条**。
**反向验证**：把路径改回 `_db_path(settings)` → 对应测试立即失败 ✅

**写测试时又抓到一个自己引入的 bug**：第一版修复漏了 except 里的
`_db_auto = None` 赋值，`if` 会 NameError —— 测试直接暴露。

`pytest` 1683 → **1689 全绿**。

## ⚠ 用户**不需要重启面板**

这次修的是 `gxks_work.py`（**独立脚本**，面板每次做练习都**新起子进程**），
子进程启动时读最新代码。**直接再做一节练习即可验证**，不用重启面板。

## 交接块

- **进行中**：无
- **下一步第一个动作**：提交 → 用户**直接再做一节练习**（不用重启面板）
- **阻塞点**：无
