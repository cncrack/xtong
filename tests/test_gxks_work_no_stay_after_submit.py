"""自动交卷成功后**不该再进入人工复核驻留**。

## 2026-12-10 修的真 bug

驻留条件原来是：

    if work_review and result.get("filled"):

**自动交卷成功后（`submitted=True`）也会进入 `_await_confirm_and_reclaim`**，
在那里等「确认交卷」，**最多 600 秒**。

用户实测：5.5 自动交卷成功、入库成功、已返回学习入口，
但**脚本进程没退出**（在等确认）→ 面板认为「该账号有任务在跑」→
点 5.6 做练习被拦。

## 修复

    if work_review and result.get("filled") and not result.get("submitted"):

**已自动交卷就不该再驻留** —— 交卷、入库、回列表都做完了。
人工复核路径（`submitted=False`）保持原有行为不变。

## 测试钉死

1. 条件必须排除 `submitted`
2. 只统计**代码行**（注释里也写了原条件，不能算）
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")


def _code_lines() -> list[str]:
    """**去掉注释行**后的代码行（注释里也可能提到条件，不能算）。"""
    return [l for l in WORK.split(chr(10))
            if not l.strip().startswith("#")]


def _stay_condition() -> str:
    """取出驻留条件那一行（只看代码行）。"""
    for l in _code_lines():
        if 'if work_review and result.get("filled")' in l:
            return l.strip()
    raise AssertionError("找不到驻留条件")


def test_stay_excludes_submitted():
    """⚠ **钉死**：已自动交卷（submitted=True）就不该驻留。"""
    cond = _stay_condition()
    assert 'not result.get("submitted")' in cond, (
        "驻留条件必须排除已自动交卷的情况，否则脚本会白等 600 秒，"
        "面板误报「有任务在跑」")


def test_stay_still_applies_to_manual_path():
    """人工复核路径（没自动交卷）仍要驻留 —— 原有行为不能被改坏。"""
    cond = _stay_condition()
    assert 'result.get("filled")' in cond
    assert "work_review" in cond


def test_comment_records_the_bug():
    """注释里要留错误假设的痕迹（AGENTS：删掉 = 下次再犯）。"""
    i = WORK.find("2026-12-10 修的真 bug：原来条件是")
    assert i > 0, "缺少 bug 说明注释"
    seg = WORK[i:i + 600]
    assert "有任务在跑" in seg or "600" in seg


def test_no_double_stay():
    """脚本里只允许**一处**驻留条件（防止以后又加一处）。"""
    n = sum(1 for l in _code_lines()
            if 'if work_review and result.get("filled")' in l)
    assert n == 1, "驻留条件出现 %d 处，应为 1" % n
