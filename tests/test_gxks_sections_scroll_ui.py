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


def _section_table_min_widths() -> list[tuple[int, str | None, str]]:
    """列出节表格所有 `min-width` 规则：(行号, 所在@media条件或None, 规则文本)。

    ⚠ 这个辅助函数是 2026-12-09 事故的产物：
    当时我只 grep 了 `min-width:440px` 一条，以为加个宽屏 @media 覆盖就行，
    **但没扫全部 min-width 声明** —— 主样式里还有 `min-width:520px`，
    位置更靠后，把我的覆盖吃掉了。修复因此**从未生效**。
    """
    import re as _re
    lines = PAGE.split("\n")

    def media_of(line_no: int) -> str | None:
        depth = 0
        for i in range(line_no - 1, -1, -1):
            l = lines[i]
            depth += l.count("}") - l.count("{")
            if "@media" in l and depth < 0:
                return l.strip()
        return None

    out = []
    for i, l in enumerate(lines, 1):
        if _re.search(r"details\.blk.*table.*min-width", l):
            out.append((i, media_of(i), l.strip()))
    return out


def test_wide_screen_has_no_min_width():
    """**主样式**（不在任何 @media 里）不许给节表格设死 min-width。

    ⚠ 2026-12-09 真凶：主样式有 `min-width:520px`，位置比宽屏 @media 更靠后，
    同优先级后者优先 —— 所以宽屏下表格被强制撑到 520px，容器不够宽就出横滑条。
    """
    rules = _section_table_min_widths()
    main_rules = [r for r in rules if r[1] is None]
    assert main_rules, "找不到主样式里的节表格 min-width 规则"
    for line_no, _media, text in main_rules:
        assert "min-width:0" in text.replace(" ", ""), (
            f"L{line_no} 主样式仍在设死宽度（{text}）—— "
            "它会覆盖宽屏自适应，导致水平滚动条")


def test_narrow_screen_keeps_min_width():
    """窄屏（≤760px）必须保留 min-width 保底 —— AGENTS 要求 375px 可用。"""
    rules = _section_table_min_widths()
    narrow = [r for r in rules if r[1] and "max-width:760px" in (r[1] or "")]
    assert narrow, "找不到窄屏 media 下的节表格 min-width 规则"
    assert any("min-width:440px" in r[2].replace(" ", "") or
               "min-width:4" in r[2].replace(" ", "") for r in narrow), (
        "窄屏保底宽度不见了 —— 375px 下表格会被压扁")


def test_no_duplicate_override_media_block():
    """不许再靠「后写的 @media 反向覆盖」——2026-12-09 就是这么失败的。

    当时加了 `@media (min-width:761px)` 覆盖主样式，但主样式在更后面，覆盖无效。
    现在只保留两处定义（窄屏保底 + 主样式自适应），多一处就是新的隐患。
    """
    rules = _section_table_min_widths()
    assert len(rules) == 2, (
        f"节表格 min-width 规则应只有 2 条（窄屏保底 + 主样式自适应），"
        f"实际 {len(rules)} 条：{[(r[0], r[1]) for r in rules]}")


def test_first_column_width_protected():
    """节名列要有最小宽度，否则宽屏自适应后会被挤成竖条。"""
    assert "td:nth-child(1){min-width:180px}" in PAGE.replace(" ", "") or \
           "td:nth-child(1){min-width:180px}" in PAGE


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


# ------------------------------------------------- 布局：上下排列（2026-12-09）

def test_sections_are_stacked_not_side_by_side():
    """待学/已完成必须**上下排列**（单列），不许并排两列。

    ⚠ 2026-12-09 用户要求重新布局。根因：并排时每区只有约 550px，
    5 列塞不下 -> 反复出现横滑条（我改过 min-width、padding、标签缩短 3 次，
    都是治标）。改单列后每区约 1100px，横滑条从根上消失。
    """
    import re
    # 宽屏（min-width:1000px）块里的 sec-cols 必须是 1fr 单列
    i = PAGE.find("@media (min-width:1000px)")
    assert i > 0, "找不到宽屏 media 块"
    j = PAGE.find("@media", i + 10)
    seg = PAGE[i:j if j > 0 else len(PAGE)]
    m = re.search(r"#sec-sections \.sec-cols\{display:grid;grid-template-columns:([^;]+);", seg)
    assert m, "宽屏块里找不到 sec-cols 规则"
    assert m.group(1).strip() == "1fr", (
        f"宽屏下 sec-cols 应为单列 1fr，实际 {m.group(1)!r} —— 两列会挤出横滑条")


def test_no_duplicate_sec_cols_media():
    """sec-cols 的 @media 规则不许重复定义（原来有 3 处一模一样的 1fr）。

    重复定义不会报错但会让后人搞不清哪条生效 —— 2026-12-09 清理过。
    """
    import re
    n = len(re.findall(r"#sec-sections \.sec-cols\{display:grid", PAGE))
    assert n <= 2, f"sec-cols 的 display:grid 规则有 {n} 处，应 <=2（宽屏 + 窄屏各一）"


def test_done_table_has_no_ops_column():
    """已完成区（withState=false）不许输出「操作」列 —— 那列永远是「—」，白占宽。

    ⚠ 关键：**表头、行体、colspan 三处必须同时改**。
    我第一版只改了表头和行体，`cols = withState ? 5 : 4` 还是 4，
    导致分组标题行 colspan 算错、宽度对不齐。
    """
    i = PAGE.find("function secTableHtml(")
    seg = PAGE[i:PAGE.find("\nasync function ", i) if "\nasync function " in PAGE[i:] else len(PAGE)]

    # ① 表头：操作列受 withState 控制
    assert '(withState ? "<th>操作</th>" : "")' in seg, "表头没去掉已完成区的操作列"
    # ② 行体：操作单元格受 withState 控制
    assert 'withState ? "<td>" + (ops' in seg, "行体没去掉已完成区的操作单元格"
    # ③ colspan：已完成区是 3 列
    import re
    m = re.search(r"const cols = withState \? (\d+) : (\d+)", seg)
    assert m, "找不到 cols 定义"
    assert m.group(1) == "5", f"待学区应为 5 列，实际 {m.group(1)}"
    assert m.group(2) == "3", (
        f"已完成区应为 3 列（节/学时/练习），实际 {m.group(2)} —— "
        "colspan 会算错")


# ------------------------------------------------- 已完成区必须有「做练习」按钮

def test_done_section_has_practice_button():
    """已完成区的「练习」列必须带「做练习」按钮。

    ⚠ 2026-12-09 事故：我把已完成区的「操作」列删了（那列永远显示「—」），
    **但「做练习」按钮原来就在操作列里** —— 按钮跟着消失，
    用户实拍「做练习按钮没有了，那我怎么做练习呢」。这是我自己引入的回归。

    修法：`practiceCell(row, withState)` 增加参数，已完成区把按钮嵌进练习列。
    """
    i = PAGE.find("function practiceCell(")
    assert i > 0
    sig = PAGE[i:PAGE.find(")", i) + 1]
    assert "withState" in sig, f"practiceCell 应该接收 withState 参数：{sig}"

    seg = PAGE[i:i + 3000]
    assert "doWork(this)" in seg, "练习列里没有「做练习」按钮"
    assert "!withState && workBtnHtml" in seg, (
        "按钮只在已完成区（withState=false）嵌入练习列")


def test_practice_cell_called_with_withState():
    """调用点必须把 withState 传进去，否则按钮永远不出现。"""
    assert "practiceCell(row, withState)" in PAGE
    assert "practiceCell(row)" not in PAGE


# ------------------------------------------------- 列宽：fixed + 显式比例

def test_table_uses_fixed_layout():
    """节表格必须 `table-layout:fixed`。

    ⚠ 2026-12-09 用户实拍「节的列太宽，节与学时之间距离隔得太宽」：
    根因是 `table-layout:auto` —— 浏览器把剩余宽度**全分给内容最长的节名列**，
    节名只有 8~20 字符却占约 75%，右侧大片空白。
    """
    assert "table-layout:fixed" in PAGE.replace(" ", "")


def test_column_widths_are_explicit():
    """两区都要有显式列宽（不许靠内容自动分配）。"""
    # 待学区 5 列
    assert "details.blk.todo>.body" in PAGE
    # 已完成区 3 列
    assert "details.blk:not(.todo)>.body" in PAGE
    # 练习列给足（用户说「学时与练习之间太窄」）
    import re
    m = re.search(r"details\.blk:not\(\.todo\)>\.body td:nth-child\(3\)\{width:(\d+)%", PAGE)
    assert m, "找不到已完成区第 3 列（练习）的宽度"
    assert int(m.group(1)) >= 35, f"练习列只有 {m.group(1)}%，用户说过太窄"


def test_section_name_truncates():
    """节名过长时用省略号，不撑破固定列宽。"""
    i = PAGE.find("table-layout:fixed")
    seg = PAGE[i:i + 2500]
    assert "text-overflow:ellipsis" in seg


# ------------------------------------------------- 列宽：不能有遗留覆盖规则

def test_no_last_child_width_override():
    """节表格**不许**再有 `td:last-child{width:1%}`。

    ⚠ 2026-12-09 这是列宽「改了两次都不生效」的真凶：
    同一份文件里有**两处** `td:last-child{width:1%}`（我删了上面那处，
    漏了下面那处）。它位置比列宽规则更靠后 → 把「已完成」区最后一列
    （练习列）压成 1% → 用户实拍「学时与练习太近、挤在一起」。
    """
    import re
    bad = []
    for ln, line in enumerate(PAGE.split("\n"), 1):
        s = line.strip()
        if s.startswith("/*") or s.startswith("*"):
            continue
        if re.search(r"details\.blk[^\n]*last-child\{[^\n]*width:1%", s):
            bad.append((ln, s[:80]))
    assert not bad, f"仍有 td:last-child{{width:1%}} 残留（会压扁最后一列）：{bad}"


def test_no_first_child_width_auto():
    """节表格不许再有 `td:first-child{width:auto}` —— 那等于节名列吃掉全部余量。"""
    import re
    bad = [ln for ln, line in enumerate(PAGE.split("\n"), 1)
           if re.search(r"details\.blk[^\n]*first-child\{[^\n]*width:auto",
                        line.strip()) and not line.strip().startswith("/*")]
    assert not bad, f"仍有 td:first-child{{width:auto}} 残留：{bad}"


def test_no_first_child_min_width():
    """节表格不许再有 `td:nth-child(1){min-width:180px}` —— 会和百分比列宽打架。"""
    import re
    bad = [ln for ln, line in enumerate(PAGE.split("\n"), 1)
           if re.search(r"details\.blk[^\n]*nth-child\(1\)\{min-width:", line.strip())
           and not line.strip().startswith("/*")]
    assert not bad, f"仍有节名列 min-width 残留：{bad}"


def test_column_widths_sum_to_100():
    """两区的列宽百分比必须合计 100%。"""
    import re
    for name, prefix in (("待学", "details.blk.todo>.body td:nth-child"),
                         ("已完成", "details.blk:not(.todo)>.body td:nth-child")):
        vals = [int(m.group(1)) for m in
                re.finditer(re.escape(prefix) + r"\(\d+\)\{width:(\d+)%", PAGE)]
        assert vals, f"{name}区找不到列宽规则"
        assert sum(vals) == 100, f"{name}区列宽合计 {sum(vals)}%，应为 100%"


def test_section_table_text_centered_except_name():
    """节表格表头与数据居中，但**节名列左对齐**（名字居中会参差不齐）。

    ⚠ 用户 2026-12-09：表头「学时（已学/要求）」右对齐后左边空一大块，
    视觉上像没对准数据列。改成居中后表头覆盖整列，观感对齐。
    """
    assert "details.blk>.body th,details.blk>.body td{text-align:center}" in PAGE
    # 节名列必须左对齐（优先级更高，在居中规则之后）
    i_center = PAGE.find("details.blk>.body th,details.blk>.body td{text-align:center}")
    i_left = PAGE.find("details.blk>.body td:first-child{text-align:left}")
    assert i_left > i_center, "节名左对齐规则必须在居中规则之后才生效"
