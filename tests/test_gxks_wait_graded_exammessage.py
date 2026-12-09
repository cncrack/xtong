"""`wait_graded` 必须**认两个页面**：`viewExam.aspx` 和 `ExamMessage.aspx`。

## 2026-12-10 修的真 bug

`wait_graded` 原来**只认 `viewExam.aspx`**。但平台交卷后的实际行为是
**停在 `ExamMessage.aspx`（交卷成功页），不会自动跳**判分页 ——
只有用户点「查看答卷」按钮才会跳。

于是脚本一直等不到 `viewExam`，**等到超时报错**：

    [WARN] 判分页入库未完成：交卷后没等到判分页（viewExam.aspx）

表现：用户实测「自动提交后停留在交卷页面很久，回到列表后已完成列表
不更新（没成绩、没入库）」。

## ⚠ 这是同类坑的重演

`scripts/gxks_work.py` 的 `_find_review` **早就处理了 ExamMessage**
（2026-11-28 修的，注释里写得很清楚）。但 `wait_graded` 没跟上 ——
**两处口径不一致**。这正是 AGENTS「同类点审计」要抓的情况。

## 测试钉死

1. 两个 URL 都要认
2. 遇到 ExamMessage 要**主动导航**到判分页
3. 拼出来的 URL 格式正确（与 `_find_review` 一致）
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = (ROOT / "src" / "xxt" / "adapters" / "gxks" / "work.py").read_text(
    encoding="utf-8")


def _wait_graded_body() -> str:
    i = WORK.find("def wait_graded")
    assert i > 0
    j = WORK.find("\ndef ", i + 10)
    return WORK[i:j if j > 0 else len(WORK)]


def test_accepts_exammessage():
    """必须认 ExamMessage.aspx —— 平台交卷后停在这里，不会自动跳。"""
    body = _wait_graded_body()
    assert "ExamMessage.aspx" in body, (
        "wait_graded 必须认 ExamMessage.aspx，否则会一直等到超时")


def test_proactively_navigates_to_viewexam():
    """遇到交卷成功页要**主动跳**判分页（平台不自动跳）。"""
    body = _wait_graded_body()
    assert "page.goto" in body
    assert "viewExam.aspx?ExamID=" in body


def test_builds_url_from_exammessage_params():
    """从 ExamMessage 的 Tk_Cl_Id / Clerk_Kscj_Id 拼出判分页 URL。

    ⚠ 与 `_find_review`（gxks_work.py）的拼法要一致，不许写第二套。
    """
    body = _wait_graded_body()
    assert "Tk_Cl_Id" in body
    assert "Clerk_Kscj_Id" in body
    # 拼出来的 viewExam 要用小写参数名（与平台实际 URL 一致）
    assert "Clerk_kscj_ID=" in body


def test_still_accepts_direct_viewexam():
    """直接就在判分页的情况不能被改坏。"""
    body = _wait_graded_body()
    assert "_REVIEW_URL_RE.search(url)" in body
    assert "return" in body


def test_comment_records_the_regression():
    """注释里要留错误假设的痕迹（AGENTS：删掉 = 下次再犯）。"""
    body = _wait_graded_body()
    assert "2026-12-10" in body
    assert "只认" in body or "重演" in body


def test_both_callers_use_same_helper():
    """`wait_graded` 是公共函数，do_submit 与人工复核两条路径都用它 ——
    修一处，两处都受益。"""
    gw = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")
    assert "gwork.wait_graded(" in gw
    # 两条路径都要用到
    assert gw.count("gwork.wait_graded(") >= 2


# ------------------------------------------------- 反向验证用：拼 URL 的逻辑

def test_url_construction_matches_find_review():
    """拼出的 URL 格式要与 `_find_review` 完全一致。

    `_find_review` 用：viewExam.aspx?ExamID=<Tk_Cl_Id>&Clerk_kscj_ID=<Clerk_Kscj_Id>
    """
    gw = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")
    i = gw.find("exammessage.aspx")
    assert i > 0
    seg = gw[i:i + 800]
    assert "viewExam.aspx" in seg
    assert "ExamID=" in seg
    assert "Clerk_kscj_ID=" in seg

    body = _wait_graded_body()
    assert "viewExam.aspx?ExamID=" in body
    assert "Clerk_kscj_ID=" in body
