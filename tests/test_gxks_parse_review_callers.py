"""`parse_review_online` 的两个调用点**都要传 `exam_start_id`**。

## 2026-12-10 修的真 bug

自动交卷路径（`do_submit`）调用 `parse_review_online` 时**只传了
`start_time=""`，漏了 `exam_start_id`**。

`exam_start_id` 虽标注为可选（默认 ""），但 `parse_review_online` 内部有校验：
**判分页的 `Clerk_kscj_ID` 必须对应本次作答的 `ExamStartId`**，否则抛
`ValueError: 缺少 exam_start_id`。

用户实测：自动交卷成功、判分页也拿到了（`wait_graded` 已修好），但入库报错：

    [WARN] 判分页入库未完成：ValueError: 缺少 exam_start_id

→ 没成绩 → 已完成列表不显示「已做·100分」。

## ⚠ 两处调用口径不一致

`_await_confirm_and_reclaim`（人工复核路径）**传了** `exam_start_id`，
自动交卷路径**没传** —— 同类点审计发现。

**本测试钉死：两个调用点都必须传。**
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")


def _call_segments() -> list[str]:
    """取出每个 `parse_review_online(` 调用的参数段（到闭合括号）。"""
    out = []
    for m in re.finditer(r"practice\.parse_review_online\(", WORK):
        start = m.end()
        # 找到对应的右括号（简单计数，参数里无嵌套括号）
        depth = 1
        i = start
        while i < len(WORK) and depth > 0:
            if WORK[i] == "(":
                depth += 1
            elif WORK[i] == ")":
                depth -= 1
            i += 1
        out.append(WORK[start:i])
    return out


def test_both_callers_pass_exam_start_id():
    """⚠ **钉死**：两个调用点都必须传 `exam_start_id`。"""
    segs = _call_segments()
    assert len(segs) == 2, "应有 2 个调用点，实际 %d" % len(segs)
    for i, seg in enumerate(segs, 1):
        assert "exam_start_id=" in seg, (
            "调用点 %d 没传 exam_start_id —— 会抛 ValueError: 缺少 exam_start_id"
            % i)


def test_both_callers_pass_start_time():
    """两个调用点都必须传 `start_time`。"""
    for i, seg in enumerate(_call_segments(), 1):
        assert "start_time=" in seg, "调用点 %d 没传 start_time" % i


def test_auto_path_uses_real_start_time():
    """自动交卷路径的 `start_time` 要用**真实值**（`exam_start_time`），
    不是原来的空串。"""
    segs = _call_segments()
    # 自动交卷路径是第二个（L921 附近）
    auto = segs[1]
    assert "exam_start_time" in auto, (
        "自动交卷路径要用真实 start_time（exam_start_time），"
        "不能写死 start_time=\"\"")


def test_manual_path_unchanged():
    """人工复核路径（第一个调用点）必须保持原样（传 exam_start_id）。"""
    segs = _call_segments()
    assert "exam_start_id=" in segs[0]
    assert "start_time=" in segs[0]
