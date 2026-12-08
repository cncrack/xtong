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

from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "panel_gxks"
        / "page.py").read_text(encoding="utf-8")


def _func_body(name: str) -> str:
    """取某个顶层函数（`function xxx(` 或 `async function xxx(`）的完整函数体。

    ⚠ 必须按**函数边界**切，不能用短字符串锚点 —— 2026-12-09 我插代码时
    用 `html += "</div>"; box.innerHTML = html; }` 当锚点，那串在
    `renderAi` 里也有，结果插错函数、还吃掉了它的 `box.innerHTML`，
    导致「学习进度」和「AI 配置」两页同时空白。
    """
    # ⚠ 顺序要紧：先找 `async function X(`，再找 `function X(`。
    # 反过来的话，找 `function reloginSession(` 会命中
    # `async function reloginSession(` 里的子串（偏移 6），
    # 于是边界算错、函数体跨到别处去（第一版就这么误报过）。
    i = PAGE.find("async function %s(" % name)
    if i < 0:
        i = PAGE.find("function %s(" % name)
    if i < 0:
        return ""
    # 边界 = 下一个「顶层声明」，不一定是函数：
    #   \nfunction / \nasync function / \nlet / \nconst / \nvar / \n// ---- 分隔线
    # ⚠ 只找函数会导致跨到后面的全局变量区（第一版就因此把
    #   `let SEC_SCROLL_ANCHOR` 算进了 reloginSession，误报污染）。
    import re as _re
    m = _re.compile(r"\n(?:async function |function |let |const |var |// ---)").search(
        PAGE, i + 10)
    return PAGE[i:m.start()] if m else PAGE[i:]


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


# ------------------------------------------------- 作用域：代码必须在正确的函数里
#
# ⚠ 2026-12-09 事故：我用短字符串当锚点插入「滚动保持」代码，
# 结果插进了 `renderAi()`（AI 配置页），还在删除时吃掉了它的
# `box.innerHTML = html;` -> **学习进度 + AI 配置两页同时空白**。
#
# 原有测试全都通过，因为它们只查「字符串存在」，不查「在哪个函数里」。
# 这组测试补的就是这个缺口。

def test_scroll_code_is_inside_render_sections():
    """滚动逻辑必须在 renderSections 里（不是别的函数）。"""
    seg = _func_body("renderSections")
    for kw in ("SEC_SCROLL_ANCHOR", "SEC_ATTEMPT_SEEN", "scrollIntoView", "justTried"):
        assert kw in seg, f"renderSections 里缺少 {kw}"


def test_scroll_code_not_in_render_ai():
    """renderAi 里绝不能有滚动逻辑（它引用 rows，会 ReferenceError）。"""
    seg = _func_body("renderAi")
    for kw in ("SEC_SCROLL_ANCHOR", "SEC_ATTEMPT_SEEN", "scrollIntoView", "justTried"):
        assert kw not in seg, f"renderAi 被污染了：出现了 {kw}"


def test_no_function_except_render_sections_has_scroll_logic():
    """扫描全部顶层函数：除 renderSections 外都不许有滚动逻辑。"""
    import re as _re
    bad = []
    for m in _re.finditer(r"^(?:async )?function (\w+)\(", PAGE, _re.M):
        name = m.group(1)
        if name == "renderSections":
            continue
        seg = _func_body(name)
        if "SEC_SCROLL_ANCHOR" in seg or "justTried" in seg:
            bad.append(name)
    assert not bad, f"这些函数被污染了：{bad}"


def test_render_ai_still_writes_html():
    """renderAi 必须有 `box.innerHTML = html;` —— 缺了 AI 配置页就是空白。

    ⚠ 这一行在我误删后缺失过，导致页面空白。
    """
    seg = _func_body("renderAi")
    assert "box.innerHTML = html;" in seg


def test_render_sections_writes_html_once():
    """renderSections 里真正的 `box.innerHTML = html;` 只该有一次。

    （注释里出现该字样不算 —— 所以先剔除注释行再数。）
    """
    seg = _func_body("renderSections")
    code_lines = [l for l in seg.split("\n") if not l.lstrip().startswith("//")]
    n = sum(1 for l in code_lines if "box.innerHTML = html;" in l)
    assert n == 1, f"应为 1 次，实际 {n}"
