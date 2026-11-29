"""前端函数不许引用「不属于自己作用域」的变量（2026-11-30 实拍 bug）。

## 事故

`secTableHtml(rows, withState)` 的函数体里引用了 `state`，但：
- 参数只有 `rows` / `withState`
- 页面里 `state` 是 **`load()` 的局部变量**（`const state = await r.json()`）
- 全局那个叫 **`STATE`**（大写，`let STATE = null`）

⇒ 一执行就 `ReferenceError: state is not defined`
⇒ 整个节列表渲染失败 → 用户看到「两个账号下面的学习进度列表都为空了」

## 为什么之前的测试没抓到

既有测试只断言「某段字符串存在」，**不检查变量作用域**。
`"state.jobs" in PAGE` 能通过，但那段代码根本跑不起来。

## 这条测试补的就是这个洞

对每个 `function xxx(...)`：
  ① 收集参数名 + 函数体内 `let/const/var` 声明的名字 + `catch/for-of` 变量
  ② 收集文件顶层全局变量 + JS 内置
  ③ 扫函数体内形如 `名字.属性` 的引用
  ④ 凡是**不在自己作用域**、也**不是全局/内置**的 → 报错

白名单用于排除已知的合法情况（如箭头函数参数、模板字符串片段）。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PAGE_PATH = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "panel_gxks"
             / "page.py")
PAGE = PAGE_PATH.read_text(encoding="utf-8")

#: JS 内置与浏览器全局
_JS_GLOBALS = set("""
window document console Math JSON Object Array String Number Boolean Date RegExp
Promise Map Set WeakMap Symbol Error TypeError RangeError EventSource
setTimeout clearTimeout setInterval clearInterval requestAnimationFrame
fetch alert confirm prompt encodeURIComponent decodeURIComponent
parseInt parseFloat isNaN isFinite structuredClone
localStorage sessionStorage location navigator history performance
undefined null true false this arguments
""".split())

#: 已知合法但不属于「变量作用域」的标识符（模板片段、对象字面量键等误报）
_ALLOWED = {
    "e", "ev", "err", "exc",       # catch 变量（正则抓不到 catch 时兜底）
}


def _strip_strings(line: str) -> str:
    """去掉行内字符串字面量与注释，避免把说明文字当代码。

    ⚠ 必须去注释：本项目注释是中文，里面常有 `见 .b-tags`、`gxks_work.py` 这类
    字样，不去掉会大量误报（第一版就是被这个坑到了）。
    """
    line = re.sub(r"//.*$", "", line)              # 行尾 // 注释
    line = re.sub(r"/\*.*?\*/", "", line)          # 行内 /* */
    line = re.sub(r'"[^"]*"', '""', line)
    line = re.sub(r"'[^']*'", "''", line)
    line = re.sub(r"`[^`]*`", "``", line)
    return line


def _top_level_globals(lines: list[str]) -> set[str]:
    """顶层（无缩进）的 let/const/var 声明。"""
    out: set[str] = set()
    for l in lines:
        m = re.match(r"^(?:let|const|var)\s+(\w+)", l)
        if m:
            out.add(m.group(1))
    return out


def _functions(lines: list[str]):
    """产出 (起始行号, 函数名, 参数列表, body 行列表)。"""
    starts = [i for i, l in enumerate(lines)
              if re.match(r"^(?:async\s+)?function\s+\w+\s*\(", l.strip())]
    for idx, s in enumerate(starts):
        e = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
        m = re.match(r"^(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)", lines[s].strip())
        if not m:
            continue
        params = [p.strip().split("=")[0].strip()
                  for p in m.group(2).split(",") if p.strip()]
        yield s, m.group(1), params, lines[s:e]


def _local_names(body: list[str]) -> set[str]:
    out: set[str] = set()
    # 用**去注释后**的文本扫声明，避免注释里的字样干扰
    text = "\n".join(_strip_strings(l) for l in body)

    # ⚠ 必须支持**逗号分隔的多变量声明**：
    #   const box = el("runlog"), meta = el("runlog-meta");
    # 只抓第一个会漏掉 meta —— 第一版就是这么误报 6 处的。
    for m in re.finditer(r"\b(?:let|const|var)\s+([^;\n]+)", text):
        decl = m.group(1)
        # 按顶层逗号切（粗略：不处理嵌套括号里的逗号，够用了）
        for part in re.split(r",(?![^(\[]*[)\]])", decl):
            name = part.strip().split("=")[0].strip()
            if re.fullmatch(r"[A-Za-z_$][\w$]*", name):
                out.add(name)
    for m in re.finditer(r"\bcatch\s*\(\s*(\w+)", text):
        out.add(m.group(1))
    for m in re.finditer(r"\bfor\s*\(\s*(?:const|let|var)\s+(\w+)", text):
        out.add(m.group(1))
    # 箭头函数 / 回调的参数：(a, b) => 与 (x) => / x =>
    for m in re.finditer(r"\(\s*([\w\s,]+?)\s*\)\s*=>", text):
        for p in m.group(1).split(","):
            p = p.strip().split("=")[0].strip()
            if p:
                out.add(p)
    for m in re.finditer(r"(?<![\w.])(\w+)\s*=>", text):
        out.add(m.group(1))
    return out


def test_no_out_of_scope_variable_reference():
    """核心检查：每个函数只引用自己作用域内的变量。"""
    lines = PAGE.split("\n")
    globals_ = _top_level_globals(lines)
    problems = []

    for start, name, params, body in _functions(lines):
        local = set(params) | _local_names(body) | globals_ | _JS_GLOBALS | _ALLOWED
        for offset, raw in enumerate(body):
            code = _strip_strings(raw)
            for m in re.finditer(r"(?<![.\w$])(\w+)\s*\.\s*\w", code):
                v = m.group(1)
                if v in local or v.isdigit():
                    continue
                problems.append((name, v, start + offset + 1, raw.strip()[:70]))

    if problems:
        msg = ["以下函数引用了不属于自己作用域、也不是全局的变量："]
        seen = set()
        for fn, v, ln, snippet in problems:
            if (fn, v) in seen:
                continue
            seen.add((fn, v))
            msg.append(f"  {fn}() 用了 `{v}`  (L{ln})  {snippet}")
        msg.append("提示：把它加成函数参数，或改用真正的全局变量（注意大小写）。")
        pytest.fail("\n".join(msg))


def test_sec_table_html_takes_state_explicitly():
    """回归：`secTableHtml` 必须显式接收 `state`。

    2026-11-30 事故：它只收 `(rows, withState)`，函数体却引用 `state`
    （`load()` 的局部变量，全局叫 `STATE`）→ ReferenceError → 节列表整块空白。
    """
    start = PAGE.index("function secTableHtml(")
    sig_end = PAGE.index(")", start)
    sig = PAGE[start:sig_end]
    assert "state" in sig.split("(", 1)[1], f"签名里没有 state 参数: {sig}"


def test_sec_table_html_callers_pass_state():
    """两个调用点都要把 state 传进去。"""
    for marker in ("secTableHtml(todoRows, true", "secTableHtml(doneRowsOrdered, false"):
        idx = PAGE.index(marker)
        line_end = PAGE.index("\n", idx)
        call = PAGE[idx:line_end]
        assert "state" in call, f"调用点没传 state: {call.strip()[:80]}"


def test_state_and_STATE_are_different_things():
    """确认这俩确实是两个变量（避免以后有人「统一改名」把修复改回去）。"""
    lines = PAGE.split("\n")
    assert any(re.match(r"^let STATE\b", l) for l in lines), "全局 STATE 不见了"
    assert any("const state = await r.json()" in l for l in lines), (
        "load() 里的局部 state 不见了 —— 如果全局统一成小写，"
        "本修复的前提就变了，需要重新评估")
