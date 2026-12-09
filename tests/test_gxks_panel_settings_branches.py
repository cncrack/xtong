"""面板设置保存：`DEFAULTS` 的每个键必须有 `save()` 写入分支。

## 为什么必须有这条测试（2026-12-10 实测真 bug）

`auto_submit` 加了 `DEFAULTS`、加了保存接口白名单，但**漏了 `save()` 里的
写入分支** → 前端提交了、接口回「已保存」、`saved_keys` 也回了，
**DB 里根本没写**，值还是默认。用户实测：「面板上设了开关、保存也提示成功，
做练习却不自动交」。

这是本项目**第三次**踩「配置改了没效果」这类静默坑（前两次：
2026-11-06 `except: pass` 吞写失败、2026-11-07 白名单没放行）。
**加新键必须改三处**，少一处就是坑。

本测试把「三处齐全」变成**机制**：遍历 `DEFAULTS`，逐个检查 `save()` 里有
对应写入分支，漏一个立刻红。
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "src/xxt/store" / "gxks_panel_settings.py").read_text(encoding="utf-8")
APP = (ROOT / "src/xxt/panel_gxks" / "app.py").read_text(encoding="utf-8")


def _save_body() -> str:
    """取出 `save()` 函数的**完整源码**（签名 + 函数体）。

    ⚠ 2026-12-10 第一版用 `{`/`}` 计数找函数体 —— **Python 用缩进，不用括号**，
    那个写法对 Python 完全无效（返回了错误片段，导致 4 条测试全红，暴露的是
    测试自身的 bug 而非被测代码）。改回用 AST，可靠且不会因缩进风格变化失效。
    """
    tree = ast.parse(STORE)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "save":
            seg = ast.get_source_segment(STORE, node)
            assert seg, "save() 取不到源码"
            return seg
    raise AssertionError("找不到 save()")


def _save_branches() -> set[str]:
    """`save()` 里所有 `if "xxx" in items:` 的键名。"""
    body = _save_body()
    return set(re.findall(r'if\s+"([^"]+)"\s+in\s+items:', body))


def _load_branches() -> set[str]:
    """`load()` 里所有 `if name == "xxx"` 的键名。

    ⚠ **加配置键必须同时改 save() 和 load()**：save 负责写、load 负责读+转换。
    2026-12-10 就漏了 load() 的转换分支 —— save 写了 "true"，load 读到却不转换，
    输出仍是默认 False，表现为「保存说成功、开关还是关的」。
    """
    tree = ast.parse(STORE)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "load":
            seg = ast.get_source_segment(STORE, node)
            assert seg
            return set(re.findall(r'if\s+name\s*==\s*"([^"]+)"', seg))
    raise AssertionError("找不到 load()")


def _defaults_keys() -> list[str]:
    """`DEFAULTS` 字典的所有键（按声明顺序）。"""
    tree = ast.parse(STORE)
    for node in ast.walk(tree):
        # ⚠ DEFAULTS 带类型注解（`DEFAULTS: dict[str, Any] = {...}`），
        # 在 AST 里是 **AnnAssign** 而非 Assign —— 只认 Assign 会找不到（实测踩过）。
        target = None
        value = None
        if isinstance(node, ast.Assign):
            if node.targets and isinstance(node.targets[0], ast.Name):
                target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name):
                target, value = node.target.id, node.value
        if target == "DEFAULTS" and isinstance(value, ast.Dict):
            return [k.value for k in value.keys if isinstance(k, ast.Constant)]
    raise AssertionError("找不到 DEFAULTS")


def test_every_default_has_save_branch():
    """⚠ **钉死**：DEFAULTS 里每个键都必须有 save() 写入分支。

    漏一个 = 前端能提交、接口说已保存、但 DB 没写 = 用户眼里「改了没效果」。
    """
    keys = _defaults_keys()
    assert len(keys) >= 7, "DEFAULTS 键数异常: %s" % keys
    branches = _save_branches()
    missing = sorted(k for k in keys if k not in branches)
    assert not missing, (
        "DEFAULTS 有 %s，但 save() 里没有对应写入分支 —— "
        "会静默不写入（改了没效果）。请补 save() 里的分支。" % missing)


def test_every_default_has_load_branch():
    """⚠ **钉死**：DEFAULTS 里每个键都必须有 load() 转换分支。

    2026-12-10 实测漏过：save 写了值、load 读到但不转换 -> 输出仍是默认值。
    """
    keys = _defaults_keys()
    branches = _load_branches()
    missing = sorted(k for k in keys if k not in branches)
    assert not missing, (
        "DEFAULTS 有 %s，但 load() 里没有对应转换分支 —— "
        "写进去的值读不出来，仍是默认。请补 load() 里的分支。" % missing)


def test_auto_submit_branch_writes_bool():
    """auto_submit 是布尔，要按 'true'/'false' 写（与 reload 一致）。"""
    body = _save_body()
    i = body.find('if "auto_submit" in items:')
    assert i > 0, "save() 缺 auto_submit 分支"
    seg = body[i:i + 400]
    assert 'PREFIX + "auto_submit"' in seg
    assert "true" in seg and "false" in seg


def test_save_allowlist_matches_defaults():
    """保存接口白名单必须覆盖 DEFAULTS 全部键（写侧与存侧一致）。"""
    i = APP.find("allowed = (")
    seg = APP[i:APP.find(")", i) + 1]
    allowed = set(re.findall(r'"([^"]+)"', seg))
    defaults = set(_defaults_keys())
    missing = sorted(defaults - allowed)
    assert not missing, (
        "保存白名单漏了 %s —— 前端提交后会被过滤，又是「改了没效果」" % missing)


def test_save_roundtrip_auto_submit():
    """端到端：save(auto_submit=True) 后 load() 要读到 True。

    这条测的是**真实行为**（写进临时 DB），不是只看代码结构。
    """
    import tempfile
    import sqlite3

    from xxt.store import gxks_panel_settings as gps

    d = Path(tempfile.mkdtemp())
    db = d / "t.db"
    # 先建 meta 表（真实 DB 里已有，这里模拟）
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    c.commit()
    c.close()

    out = gps.save(db, {"auto_submit": True})
    assert out.get("auto_submit") is True, "save 回包应反映新值，实际 %r" % out
    again = gps.load(db).get("auto_submit")
    assert again is True, "save 后 load 应读到 True，实际 %r" % again

    # 再存 False，确认能改回去
    out2 = gps.save(db, {"auto_submit": False})
    assert gps.load(db).get("auto_submit") is False
