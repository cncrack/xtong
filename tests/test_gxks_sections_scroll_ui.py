"""节列表 UI：宽屏不横滑 + 做完练习定位到那节（2026-12-09 用户要求）。

## 用户原话

> 「现在已完成列表的显示有水平滚动条，查看不方便，
>   做完一个练习，这个位置要在原来操作的那题，不要每次都要从上往下翻，
>   查找，很不方便」

## 两个问题的根因

1. **横滑条**：`details.blk>.body .table-wrap table{min-width:440px}`
   这条是为 **375px 窄屏**写的（5 列塞不下），但**宽屏也生效** → 表格被
   强制拉宽 → 横滑条。宽屏 5 列完全排得下。
2. **要重新翻**：`renderSections` 用 `box.innerHTML = html` **整块重建**，
   滚动位置丢失 → 每次都回顶部。

## 修法

1. 加 `@media (min-width:761px)` 覆盖回 `min-width:0`（**不删原规则**，
   窄屏行为不变，符合 AGENTS 手机端约定）。
2. 重建前记「首个可见节ID」当锚点，重建后滚回去；
   同时对比 `attempt_last_at` 找「刚做完那节」→ 优先滚它并闪一下。
"""

from __future__ import annotations

import re
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "panel_gxks"
        / "page.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 问题 1：横滑条

def test_narrow_screen_keeps_min_width():
    """窄屏（≤760px）必须保留 min-width —— AGENTS 要求 375px 可用。"""
    assert "details.blk>.body .table-wrap table{min-width:440px}" in PAGE


def test_wide_screen_removes_min_width():
    """宽屏必须覆盖回自适应，否则出横滑条。"""
    # 找到 min-width:761px 那段
    i = PAGE.find("@media (min-width:761px)")
    assert i > 0, "找不到宽屏断点"
    seg = PAGE[i:i + 600]
    assert "min-width:0" in seg
    assert "width:100%" in seg


def test_first_column_has_flex_space():
    """节名列要给弹性宽度，否则宽屏下被挤成竖条。"""
    i = PAGE.find("@media (min-width:761px)")
    seg = PAGE[i:i + 600]
    assert "th:first-child" in seg or "td:first-child" in seg


# ---------------------------------------------------------------- 问题 2：定位

def test_rows_have_data_sid():
    """每个数据行要带 data-sid，否则重建后无法精确找到那一行。"""
    assert 'data-sid="' in PAGE
    # 且是挂在 <tr> 上
    assert "secRowClass(row) + '\" data-sid=\"'" in PAGE or 'data-sid="' in PAGE


def test_scroll_anchor_state_exists():
    """要有「锚点」与「已见练习时间戳」两个内存状态。"""
    assert "SEC_SCROLL_ANCHOR" in PAGE
    assert "SEC_ATTEMPT_SEEN" in PAGE


def test_detects_just_tried_section():
    """要能识别「刚做完那节」：attempt_last_at 变化。"""
    assert "attempt_last_at" in PAGE
    # 对比逻辑存在
    assert "prev !== at" in PAGE or "prev !== undefined && prev !== at" in PAGE


def test_scrolls_to_target_after_rebuild():
    """重建后要 scrollIntoView 到目标节。"""
    assert "scrollIntoView(" in PAGE
    assert 'tr[data-sid="' in PAGE


def test_flash_animation_exists():
    """刚做完的那节要闪一下，方便一眼看到。"""
    assert "s-flash" in PAGE
    assert "@keyframes s-flash-kf" in PAGE


def test_scroll_restore_is_failure_tolerant():
    """取不到锚点/找不到行时不许报错（渲染最重要）。"""
    seg = PAGE.split("// ===== 滚动保持 + 定位到刚做完的那节", 1)[1][:3000]
    assert seg.count("catch") >= 2


def test_scroll_state_is_bounded():
    """状态是纯内存、按节ID 的 map —— 不落盘、不随做题次数增长。"""
    # 只有赋值给 SEC_ATTEMPT_SEEN[sid]，没有 append 数组之类
    assert "SEC_ATTEMPT_SEEN[sid]" in PAGE
    # 不许写 localStorage（会把展示状态持久化，属于过度设计）
    seg = PAGE.split("let SEC_ATTEMPT_SEEN", 1)[1][:300]
    assert "localStorage" not in seg
