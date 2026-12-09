"""面板设置的读写（gxks 库的 `meta` 表）。

## 为什么单独一个模块（2026-11-03 用户问「panel.reload 配置项在页面哪里」）

用户要在**页面上**能改，而不是只能编辑 `config/settings.local.toml`。
所以这些开关必须能**运行时改、立即生效**（不像 toml 要重启才读）。

## 为什么不用超星那套 `app_config`

gxks 库里**没有 `app_config` 表**，只有 `meta`（见 `schema_gxks.py`）。
照抄超星的 `app_config` 会得到"能存但读不到"的假功能 —— 与
`gxks_ai_config` 当初踩的坑一模一样，所以这里独立一个模块。

## 存哪

`meta` 表，键前缀 `panel.`：

| 键 | 含义 | 默认 |
|---|---|---|
| `panel.reload` | 改代码后面板自动重启 | `true` |
| `panel.poll_seconds` | 前端轮询间隔（秒） | `4` |

⚠ `panel.reload` **改完要重启面板才生效** —— 它决定的是 uvicorn 启动时
用不用 reload，不能热改自己。这是唯一的例外，其余都是即改即用。

## 关于 `reload` 的一个坑（2026-11-04 查明又修好）

11-03 把它设为默认开，理由是「刷课是独立子进程，面板重启不碰它」——
**这条假设当时是错的**：Windows 上父进程被强杀会**连带终止整棵进程树**
（`_spawn_script` 没给 `DETACHED_PROCESS`），刷课脚本一起死
（日志末尾 `KeyboardInterrupt`），任务中断且**不会自动切下一节**。

今天从根上修好了：`app._spawn_script()` 给子进程加了 `DETACHED_PROCESS`
⇒ 面板重启/热重载不再影响正在跑的刷课 ⇒ 热重载可以安全地默认开着。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

PREFIX = "panel."

DEFAULTS: dict[str, Any] = {
    # ⚠ 2026-11-04：**改回默认开**（今天早些时候曾改成关）。
    #
    # 背景：11-03 设成默认开，理由是「刷课是独立子进程，面板重启不碰它」——
    # **这条假设当时是错的**（Windows 上父进程死 → 整棵进程树死 → 刷课被误杀，
    # 2026-11-04 连续踩到两次）。
    #
    # 现在从根上修好了：`_spawn_script` 给子进程加了 `DETACHED_PROCESS`
    # （脱离父进程的 Job Object）⇒ **面板重启/热重载不再影响正在跑的刷课**。
    # 所以热重载可以安全地默认开着 —— 用户改代码后不用手动重启面板。
    "reload": True,
    "poll_seconds": 4,
    # ---------------------------------------------------------- 并发闸（P2a，2026-11-06）
    #
    # 「同时学习上限」= **全局**同时跑几个账号的学习任务。
    # 与「账号日额度」是两回事：额度防单账号行为异常，并发防本机资源 + 出口 IP 特征。
    #
    # 默认 **2**，不是 PLAN-GXKS 里暂定的 10 —— 那份方案的风险页自己写了
    # 「配置写 10，但首日先手动压到 2~3 跑通，确认无 503/验证码再放开」。
    # 本机 10 个 Chrome 约 4~6GB 内存，且并发面在本站**完全未验证**（D12：核实期固定 1）。
    # 所以默认取保守值，想放开由用户在面板上改。
    "max_concurrency": 2,
    # 批量启动时每个账号之间随机等 0~N 秒（错峰）。
    # 默认 30：同一秒批量起 5 个任务，是「集群行为」最明显的形态（PLAN §7.3 错峰要求）。
    "start_jitter": 30,
    # ------------------------------------------------ 全局日总量闸（P2b，2026-11-06）
    #
    # `PLAN-GXKS.md` §11.6 的 `runtime.fleet_daily_minutes`：**所有账号合计**的日学习时长上限。
    # 与「每个账号自己的日额度」是两个维度：
    #   账号额度 → 防**单账号**行为异常（一个号一天学 8 小时很可疑）；
    #   全局合计 → 防**这台机器/这个出口 IP** 一天总时长异常（10 个号各学 2 小时 = 20 小时）。
    #
    # 默认 **0 = 不限**。方案里写的是 0（"0=不限"，且标注"建议不开，但要有"），
    # 因为它是最粗的一刀，开得太小会让前几个账号把配额吃光、后面的号一天都跑不了。
    "fleet_daily_minutes": 0,
    # ------------------------------------------------ 「本次跑几节」的默认值（2026-11-07）
    #
    # 面板上有两处「本次跑几节」：① 表格行内输入框（每账号可改，默认 3）
    # ② 批量「启动并学习」不弹框、直接用它。
    #
    # 用户问「这个默认 3 和面板设置项是否同步」→ **原来不**：两处都写死，改一处另一处不变。
    # 现在统一成这一项（`sections_per_run`），前端 `/api/state` 会带下来，跟着设置走。
    #
    # ⚠ 与「账号日额度」（`daily_sections`）是两回事：
    #   `daily_sections` = 这个账号**一天**最多几节（账号表属性，按账号不同）；
    #   `sections_per_run` = 点一次「学习」**这一次**最多跑几节（全局默认，可在行内改）。
    # 两者取小（账号 11-04 定下的口径），脚本侧 `run_gxks.py` 再兜一层。
    # ---------------------------------------------------------- 自动交卷开关（2026-12-09）
    #
    # 用户 2026-12-09：「可以设置开启使用，或者不使用」+「加面板开关」
    #
    # ⚠ **不需要重启面板**：这个开关只被 `scripts/gxks_work.py`（独立脚本）读，
    # 脚本**每次运行都重新读配置**，面板存进 DB 后下次跑脚本直接生效。
    # 与 `reload` 不同 —— reload 在 `serve()` 启动时读，必须重启面板才换值。
    "auto_submit": False,
    "sections_per_run": 3,
}


def _read(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return None if row is None else str(row[0])


def _write(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO meta(key,value) VALUES(?,?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, value))


def load(db_path: Path) -> dict[str, Any]:
    """读全部面板设置（缺的用默认值）。**读不到就返回默认值**，不报错。

    ⚠ 这个"读不到就回默认值"的语义是为了**面板能起来**（配置坏了不该让整个面板不可用），
    但它让调用方**无法区分**"用户没配"和"库读不到/路径传错" —— 2026-11-06 我就因此
    把目录当 db 路径传进去，拿到默认值 `reload=True`，误判成"开着却没生效"的 bug。
    需要区分时请用 `load_strict()`（诊断/排查用）。
    """
    out = dict(DEFAULTS)
    try:
        conn = sqlite3.connect(str(db_path), timeout=5)
    except sqlite3.Error:
        return out
    try:
        for name in DEFAULTS:
            raw = _read(conn, PREFIX + name)
            if raw is None:
                continue
            if name == "reload":
                out[name] = raw.strip().lower() in ("1", "true", "yes", "on")
            elif name == "auto_submit":
                # ⚠ 2026-12-10 修的真 bug：漏了这个分支。
                #
                # 加配置键要改**四处**：`DEFAULTS`、`save()` 写入分支、
                # **`load()` 转换分支**、保存接口白名单。我只改了三处，
                # 漏了这里 —— 结果 `save()` 把 "true" 写进 DB，`load()`
                # 读到了但**没有分支做布尔转换**，`out[name]` 保持 DEFAULTS
                # 里的 False。表现：面板保存说成功，重启后开关还是关的。
                #
                # 转换规则与 reload 完全一致（布尔值）。
                out[name] = raw.strip().lower() in ("1", "true", "yes", "on")
            elif name == "poll_seconds":
                try:
                    out[name] = max(1, min(60, int(raw)))
                except ValueError:
                    pass
            elif name == "max_concurrency":
                # 1~20 之间钳制。**不许 0**：0 会被读成"不限"，而这一项的意思正是
                # "限几个"，语义反过来最危险（与额度那种 0=不限 不是一个东西）。
                try:
                    out[name] = max(1, min(20, int(raw)))
                except ValueError:
                    pass
            elif name == "start_jitter":
                # 0 = 不错峰（允许），上限 120 秒：再长用户会觉得"点了半天没反应"
                try:
                    out[name] = max(0, min(120, int(raw)))
                except ValueError:
                    pass
            elif name == "fleet_daily_minutes":
                # 0 = 不限（**这里 0 确实是不限**，与 max_concurrency 相反）。
                # 上限 1440 分钟 = 24 小时，超过就没有意义了。
                try:
                    out[name] = max(0, min(1440, int(raw)))
                except ValueError:
                    pass
            elif name == "sections_per_run":
                # 1~12：点一次最多跑几节。**不许 0**（0 节等于点了不跑，是误操作）；
                # 上限 12 与前端表格行内输入框的 `cap` 一致（再大没有实际意义，
                # 单节 40+ 分钟，12 节已经是大半天）。
                try:
                    out[name] = max(1, min(12, int(raw)))
                except ValueError:
                    pass
    except sqlite3.Error:
        pass
    finally:
        conn.close()
    return out


def load_strict(db_path: Path) -> dict[str, Any]:
    """诊断专用：**分清"没配"和"读不到"**，不静默回默认值。

    返回 `{"ok", "settings", "present", "error"}`：
    - `ok=False` 表示库打不开（路径错 / 文件不在 / 不是 sqlite），`settings` 仍是可用的默认值；
    - `present` 是**数据库里真实存在的键**（如 `{"panel.reload": "false"}`），
      `load()` 回默认值时就是这些键缺失。

    只给诊断脚本与日志用；面板主路径仍走 `load()`（不能让配置问题把面板挡在门外）。
    """
    import os

    result: dict[str, Any] = {"ok": False, "settings": dict(DEFAULTS),
                              "present": {}, "error": "",
                              "db": str(db_path),
                              "db_exists": os.path.exists(str(db_path))}
    # ⚠ 文件不存在就**不要去连**：`sqlite3.connect` 会**新建**一个空库文件，
    # 一个「只读诊断」脚本因此留下副作用（诊断脚本三原则：清干净全部副作用）。
    if not result["db_exists"]:
        result["error"] = f"文件不存在：{db_path}"
        return result
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        result["error"] = f"打不开库：{exc}"
        return result
    try:
        rows = conn.execute(
            "SELECT key, value FROM meta WHERE key LIKE ?", (PREFIX + "%",)
        ).fetchall()
        result["present"] = {str(k): str(v) for k, v in rows}
        result["settings"] = load(db_path)     # 复用同一套解析，避免两处口径
        result["ok"] = True
    except sqlite3.Error as exc:
        result["error"] = f"meta 表读不了：{exc}"
    finally:
        conn.close()
    return result


def save(db_path: Path, items: dict[str, Any]) -> dict[str, Any]:
    """保存面板设置（只认白名单键），返回保存后的完整设置。

    写失败**不抛** —— 设置存不下不该让面板整个不可用，返回原值即可。

    ⚠ **必须保证 `meta` 表存在**（2026-11-06 踩到）：库里没有 `meta` 表时，
    `_write` 抛 `no such table: meta`，被下面那个 `except sqlite3.Error: pass`
    **静默吞掉** → 调用方拿到"正常"回包、`load()` 却还是默认值，
    表现为「面板上改了设置、保存也说成功，但一点效果都没有」。
    现在建表这一步用 `CREATE TABLE IF NOT EXISTS`（幂等），失败才真的吞。
    """
    try:
        conn = sqlite3.connect(str(db_path), timeout=5)
    except sqlite3.Error:
        return load(db_path)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS meta "
                     "(key TEXT PRIMARY KEY, value TEXT)")
        if "reload" in items:
            _write(conn, PREFIX + "reload",
                   "true" if items["reload"] else "false")
        if "poll_seconds" in items:
            try:
                sec = max(1, min(60, int(items["poll_seconds"])))
            except (TypeError, ValueError):
                sec = int(DEFAULTS["poll_seconds"])
            _write(conn, PREFIX + "poll_seconds", str(sec))
        if "max_concurrency" in items:
            try:
                n = max(1, min(20, int(items["max_concurrency"])))
            except (TypeError, ValueError):
                n = int(DEFAULTS["max_concurrency"])
            _write(conn, PREFIX + "max_concurrency", str(n))
        if "start_jitter" in items:
            try:
                j = max(0, min(120, int(items["start_jitter"])))
            except (TypeError, ValueError):
                j = int(DEFAULTS["start_jitter"])
            _write(conn, PREFIX + "start_jitter", str(j))
        if "fleet_daily_minutes" in items:
            try:
                f = max(0, min(1440, int(items["fleet_daily_minutes"])))
            except (TypeError, ValueError):
                f = int(DEFAULTS["fleet_daily_minutes"])
            _write(conn, PREFIX + "fleet_daily_minutes", str(f))
        if "sections_per_run" in items:
            try:
                s_n = max(1, min(12, int(items["sections_per_run"])))
            except (TypeError, ValueError):
                s_n = int(DEFAULTS["sections_per_run"])
            _write(conn, PREFIX + "sections_per_run", str(s_n))
        # ⚠ 2026-12-10 修的真 bug：`auto_submit` 加了 DEFAULTS、加了保存接口白名单，
        # **但漏了这里这个写入分支** → 前端提交了、接口说"已保存"、`saved_keys`
        # 也回了，可 DB 里根本没写（`save()` 回包走 `load()`，值还是默认 False）。
        # 现象正是用户实测的「面板上设了开关、保存也提示成功，做练习却不自动交」。
        #
        # ⚠ **加新键必须改三处**（DEFAULTS + save() 写入分支 + 保存接口白名单），
        # 少一处就是「改了没效果」的静默坑。已加测试 `test_all_defaults_have_save_branch`
        # 钉死 —— 遍历 DEFAULTS 逐个检查分支，漏一个立刻红。
        if "auto_submit" in items:
            _write(conn, PREFIX + "auto_submit",
                   "true" if items["auto_submit"] else "false")
        conn.commit()
    except sqlite3.Error:
        pass
    finally:
        conn.close()
    return load(db_path)
