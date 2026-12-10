"""`/api/state` 的 `auto_submit` 必须与 `/api/panel/settings` **同源**（都读 DB）。

## 2026-12-11 修的真 bug

`/api/state` 原来直接写：

    "auto_submit": bool(settings.raw.get("gxks", {}).get("auto_submit", False)),

**只读 toml，不读 DB** —— 而面板开关保存的是 **DB**（`panel.auto_submit`）。
于是两个接口给出相反的值（实测）：

    /api/state          -> auto_submit = False   ❌
    /api/panel/settings -> auto_submit = True    ✅

前端 L3474 用 `state.auto_submit` 显示「本次作答 · 自动交卷：开/关」，
**于是实际开着、界面却显示「关」**（用户昨天截图里正是这样）。

## 测试钉死

1. `/api/state` 不许再直接读 `settings.raw` 取 auto_submit
2. 必须走 `_auto_submit(settings)` 辅助函数
3. 辅助函数必须「DB 优先 + 异常回落 False」
4. 口径与其它配置项（`_concurrency_limit` 等）一致
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "xxt" / "panel_gxks" / "app.py").read_text(encoding="utf-8")


def _code_lines() -> list[str]:
    """只取**真实代码行** —— 排除注释行和 docstring 内的行。

    ⚠ 为什么必须排除 docstring（2026-12-11 实测）：`_auto_submit()` 的
    docstring 里**引用**了旧写法（用来记录「原来是这么写、为什么错」），
    只排除 `#` 注释不够 —— 那行会被当成"仍有旧代码"而误报。
    这里用「三引号状态机」把 docstring 整段跳过。
    """
    out = []
    in_doc = False
    for l in APP.split(chr(10)):
        s = l.strip()
        # 统计三引号出现次数（可能一行内开闭）
        n3 = s.count('"""')
        if in_doc:
            if n3 % 2 == 1:
                in_doc = False
            continue
        if n3 % 2 == 1:
            in_doc = True
            continue
        if s.startswith("#"):
            continue
        out.append(l)
    return out


def test_state_does_not_read_toml_directly():
    """⚠ **钉死**：`/api/state` 不许再直接读 toml 取 auto_submit。"""
    bad = [l.strip() for l in _code_lines()
           if '"auto_submit": bool(settings.raw.get(' in l]
    assert not bad, (
        "仍然直接读 toml —— 会导致 /api/state 与 /api/panel/settings 不一致：%s" % bad)


def test_state_uses_helper():
    """/api/state 必须走 `_auto_submit(settings)`。"""
    hits = [l.strip() for l in _code_lines()
            if '"auto_submit": _auto_submit(settings)' in l]
    assert hits, "没找到 `\"auto_submit\": _auto_submit(settings)`"


def test_helper_exists():
    assert "def _auto_submit(settings: Settings) -> bool:" in APP


def test_helper_reads_db_first():
    """辅助函数必须读 DB（`gxks_panel_settings.load(_db_path(settings))`）。"""
    i = APP.find("def _auto_submit(")
    assert i > 0
    j = APP.find("\ndef ", i + 10)
    body = APP[i:j if j > 0 else len(APP)]
    assert "gxks_panel_settings.load(_db_path(settings))" in body, (
        "必须读 DB，否则又回到「面板存 DB、接口读 toml」的老问题")
    assert '.get("auto_submit")' in body


def test_helper_falls_back_to_toml():
    """DB 没配时回落 toml（与 gxks_work.py 的优先级一致）。"""
    i = APP.find("def _auto_submit(")
    j = APP.find("\ndef ", i + 10)
    body = APP[i:j if j > 0 else len(APP)]
    assert 'settings.raw.get("gxks", {})' in body
    assert ".get(\"auto_submit\", False)" in body


def test_helper_fails_safe():
    """⚠ 读失败必须回 False（宁可不自动交卷，也不误交）。"""
    i = APP.find("def _auto_submit(")
    j = APP.find("\ndef ", i + 10)
    body = APP[i:j if j > 0 else len(APP)]
    # except 分支里 return False
    m = re.search(r"except Exception:[^\n]*\n\s+return False", body)
    assert m, "异常时必须 return False（fail-safe）"


def test_consistent_with_other_settings_helpers():
    """口径与其它配置项一致：都走 `gxks_panel_settings.load(_db_path(settings))`。"""
    for fn in ("_concurrency_limit", "_start_jitter", "_sections_per_run"):
        i = APP.find("def %s(" % fn)
        assert i > 0, "找不到 %s" % fn
        j = APP.find("\ndef ", i + 10)
        body = APP[i:j if j > 0 else len(APP)]
        assert "gxks_panel_settings.load(_db_path(settings))" in body, (
            "%s 的读法与项目口径不一致" % fn)
