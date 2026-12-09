"""自动交卷 + 自动回列表（2026-12-09 用户拍板）。

## 用户原话

> 「可以设置开启使用，或者不使用，针对课程有收集了题库里面有确认的答案」
> 「加一个『二次验证不一致时不自动交卷』的保护」
> 「这个自动交卷只针对课程章节后面的练习，如果是考试还是要人工确认」
> 「交卷入库成功后，自动回到课程入口列表是不是更合理些」

## 本次修的两个真 bug

① **门禁在交卷之后**（顺序 bug）：`build_review()` 原来在 `gwork.submit()`
   **之后**才调，所以「风险未清不自动交卷」**从来没生效过**。
② **`submit()` 走 `SubmitExam()` 会弹 confirm**：无人值守时 Playwright 默认
   dismiss（= 点"取消"）→ **根本不交卷，而且不报错**。

## 4 项门禁（全过才交）

① 入口：节列表「做练习」（有 section_id）—— 天然满足，考试不走这
② 题库：`auto_eligible`（每题客观题 + 命中平台 site 标准答案）
③ 平台未答：调平台自己的 `chkUnAnswerTm()`（权威）
④ 二次验证：任一题 `verify.agree == False` 都不交
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")
ADAPTER = (ROOT / "src" / "xxt" / "adapters" / "gxks" / "work.py").read_text(
    encoding="utf-8")


# ---------------------------------------------------------- 顺序（核心 bug）

def test_review_computed_before_submit():
    """`build_review()` 必须在 `gwork.submit()` **之前**。

    ⚠ 这是 2026-12-09 修的真 bug：原来 build_review 在交卷之后，
    「风险未清不自动交卷」从来没生效过。
    """
    i_review = WORK.find("review = build_review(plan")
    i_submit = WORK.find("gwork.submit(page, auto=True)")
    assert i_review > 0 and i_submit > 0
    assert i_review < i_submit, (
        "build_review 必须在交卷之前 —— 否则门禁永远来不及生效")


def test_gate_before_submit():
    """门禁（skip_reasons）必须在 submit 之前。"""
    i_gate = WORK.find("skip_reasons: list")
    i_submit = WORK.find("gwork.submit(page, auto=True)")
    assert 0 < i_gate < i_submit


def test_skip_sets_do_submit_false_before_submit():
    """跳过时把 do_submit 置 False，且位置在 submit 之前。"""
    i_false = WORK.find("do_submit = False")
    i_submit = WORK.find("gwork.submit(page, auto=True)")
    assert 0 < i_false < i_submit


def test_no_dead_auto_submit_skipped():
    """不许再出现交卷之后才判 auto_eligible 的死代码。"""
    assert "risky items found -> auto submit skipped" not in WORK, (
        "这是已删除的死代码（交卷后才判断，永远来不及）")


# ---------------------------------------------------------- 4 项门禁

def test_gate1_auto_eligible():
    assert 'if not review["auto_eligible"]:' in WORK


def test_gate2_platform_unanswered():
    """必须调平台自己的 chkUnAnswerTm（不是自己数 radio）。"""
    assert "gwork.chk_unanswered(page)" in WORK
    assert "def chk_unanswered(" in ADAPTER
    # 适配层里必须真的调平台的函数名
    i = ADAPTER.find("def chk_unanswered(")
    seg = ADAPTER[i:i + 2000]
    assert "chkUnAnswerTm" in seg, "必须调平台原函数 chkUnAnswerTm"


def test_gate3_verify_mismatch_stops():
    """二次验证不一致必须阻止自动交卷。"""
    assert "bad_verify" in WORK
    assert 'p["verify"].get("agree") is False' in WORK


def test_gate4_all_reasons_reported():
    """跳过时要打印每个原因（便于用户判断）。"""
    i = WORK.find("if skip_reasons:")
    seg = WORK[i:i + 600]
    assert "[!] 自动交卷已跳过" in seg
    assert "for r in skip_reasons:" in seg


# ---------------------------------------------------------- 交卷方式

def test_submit_bypasses_confirm():
    """`auto=True` 时必须直接调 btnSumbit_onclick，绕过 confirm。

    ⚠ `SubmitExam()` → `initialize()` → `confirm(...)` → 只有确认了才
    调 `btnSumbit_onclick()`。无人值守时 confirm 没人点，Playwright 默认
    dismiss → 根本不交卷。
    """
    assert "gwork.submit(page, auto=True)" in WORK
    i = ADAPTER.find("def submit(page: Any, *, auto: bool = False)")
    assert i > 0, "submit 必须有 auto 参数"
    seg = ADAPTER[i:i + 3500]
    assert "if auto:" in seg
    assert "btnSumbit_onclick" in seg
    # auto 分支要在 SubmitExam 之前
    assert seg.find("if auto:") < seg.find('typeof SubmitExam')


# ---------------------------------------------------------- 自动回列表

def test_back_to_list_after_archive():
    """入库之后要回学习入口。"""
    i_graded = WORK.find("graded = gwork.wait_graded(page)")
    i_back = WORK.find("_back_to_list(page)")
    assert i_graded > 0 and i_back > 0
    assert i_graded < i_back


def test_back_to_list_uses_main_page():
    """必须用 selectors.MAIN_PAGE（实测可用的学习入口）。"""
    i = WORK.find("def _back_to_list(")
    assert i > 0
    seg = WORK[i:i + 1800]
    assert "selectors" in seg
    assert "MAIN_PAGE" in seg


def test_back_to_list_does_not_break_result():
    """回列表失败不许影响主流程（只打警告）。"""
    i = WORK.find("def _back_to_list(")
    seg = WORK[i:i + 1800]
    assert "except Exception" in seg
    assert "[WARN]" in seg


# ---------------------------------------------------------- 语法与可解析

def test_work_script_parses():
    """整体 AST 可解析（防止我这轮改缩进改坏）。"""
    ast.parse(WORK)


def test_adapter_parses():
    ast.parse(ADAPTER)
