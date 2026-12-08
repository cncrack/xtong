"""前端 JS 语法门禁：必须用 node --check 验证（2026-12-09 事故后加）。

## 事故

我在 `page.py` 里插代码时漏了一个 `}`，`renderSections` 没闭合 →
后续 8 个函数全被吞进它内部 → `node --check` 报
`SyntaxError: Unexpected end of input` → **整个前端脚本不执行** →
用户看到「学习进度里面怎么啥都没有了」「页面数据全部没有了」。

## 为什么原有测试全过却没抓到

项目所有前端测试都是 **Python 字符串断言**（`"xxx" in PAGE`），
**从来没人检查过 JS 本身能不能解析**。语法错得再离谱也会全绿。

## 这条门禁

把 `<script>` 里的 JS 抽出来交给 `node --check`。
node 不在时 **skip 而不是 fail**（CI 环境可能没装 node，不该因此阻塞）。

## 教训（写进 AGENTS 的那条）

「改完要问：这个功能要是失效，现有测试能抓到吗？」
—— 这次答案原来是「抓不到」，现在能抓到了。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE_PATH = ROOT / "src" / "xxt" / "panel_gxks" / "page.py"



def _brace_balance(code: str) -> int:
    """数 `{}` 净差，跳过 // 注释、/* */ 注释、'...' "..." `...` 字符串。"""
    depth = 0
    i, n = 0, len(code)
    in_s = None
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if in_s:
            if ch == "\\":
                i += 2
                continue
            if ch == in_s:
                in_s = None
            i += 1
            continue
        if ch == "/" and nxt == "/":
            j = code.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == "/" and nxt == "*":
            j = code.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if ch in "\"'`":
            in_s = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        i += 1
    return depth


def _extract_js() -> str:
    """从 page.py 抽出 `<script>...</script>` 的内容。"""
    t = PAGE_PATH.read_text(encoding="utf-8")
    m = re.search(r"<script>(.*?)</script>", t, re.S)
    assert m, "page.py 里找不到 <script> 块"
    return m.group(1)


@pytest.fixture(scope="module")
def node_path() -> str:
    p = shutil.which("node")
    if not p:
        pytest.skip("没装 node，跳过 JS 语法检查（CI 可能没有）")
    return p


def test_js_syntax_is_valid(node_path: str):
    """核心门禁：前端 JS 必须能被 node 解析。

    这条能抓到：未闭合的 `{}` `()`、字符串没结尾、函数被吞进另一个函数、
    箭头函数写法错误等 —— 所有会让**整页脚本不执行**的错误。
    """
    js = _extract_js()
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "page.js"
        f.write_text(js, encoding="utf-8")
        r = subprocess.run([node_path, "--check", str(f)],
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, (
        "前端 JS 语法错误（整页脚本不会执行）：\n" + out[:2000])


def test_render_sections_is_closed():
    """`renderSections` 必须有闭合 `}` —— 2026-12-09 就是缺这个。

    判据：从 `function renderSections(` 开始，括号深度必须回到 0。
    """
    js = _extract_js()
    i = js.find("function renderSections(")
    assert i > 0, "找不到 renderSections"
    depth = 0
    started = False
    for ch in js[i:]:
        if ch == "{":
            depth += 1
            started = True
        elif ch == "}":
            depth -= 1
            if started and depth == 0:
                return          # 正常闭合
    pytest.fail("renderSections 没有闭合（缺 `}`）—— 会导致整页脚本不执行")


def test_every_top_level_function_is_closed():
    """所有顶层函数都必须闭合。

    ⚠ 只是粗略检查（正则数括号，不处理字符串里的括号）——
    精确检查由 `test_js_syntax_is_valid` 用 node 做。
    这条的价值是：**失败时能直接指出是哪个函数**，比 node 的
    「Unexpected end of input（文件末尾）」好定位得多。
    """
    js = _extract_js()
    starts = [m.start() for m in re.finditer(r"^(?:async )?function \w+\(", js, re.M)]
    bad = []
    for idx, s in enumerate(starts):
        name_m = re.match(r"(?:async )?function (\w+)\(", js[s:])
        name = name_m.group(1) if name_m else "?"
        end = starts[idx + 1] if idx + 1 < len(starts) else len(js)
        seg = js[s:end]
        # ⚠ 必须剔除注释与字符串再数 —— 本文件注释里就有
        # `html += "</div>";` 这类字样，直接 count 会失真（第一版就误报了）。
        if _brace_balance(seg) != 0:
            bad.append(name)
    assert not bad, f"这些函数的花括号不平衡（可能缺闭合 }}）：{bad}"
