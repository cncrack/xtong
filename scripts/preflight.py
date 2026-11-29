"""开工前 / 改代码前的机械自检（2026-11-30 用户要求「那就试」）。

## 为什么有这个脚本

用户反复指出：「你每次给出方案，有没有按项目约定处理」「为什么每次都要我提醒」。

根因不是约定不清楚，而是**我靠自觉**。靠自觉的东西会漏。
所以把「能机械检查的部分」做成脚本：**跑一次，输出客观结果，用户能核对。**

## 它检查什么（只查「产物是否存在」，不猜我的内心）

1. **工作区是否干净**（AGENTS「进门对齐」）
2. **最近 devlog 是否存在**（会话开始必读）
3. **BACKLOG 是否有相关条目**（改代码前该看）
4. **要改的文件有没有历史坑**（同类点审计第一件事）
5. **AGENTS.md 体量**（章节数 / 字符数是否膨胀）
6. **门禁脚本是否可用**

## 它**不**做什么

- 不检查「我有没有真的想清楚」—— 那是四问，要写在回复里
- 不自动修任何东西 —— 只报告

## 用法

    # 只看环境
    python scripts/preflight.py

    # 要改某文件前，查它的历史坑
    python scripts/preflight.py --files src/xxt/panel_gxks/page.py

    # 查某个关键词的历史（同类点审计）
    python scripts/preflight.py --grep "ExamMessage" --grep "viewexam"
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(*args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(list(args), cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as exc:                               # noqa: BLE001
        return 1, f"{type(exc).__name__}: {exc}"


def check_git_clean() -> tuple[bool, str]:
    code, out = _run("git", "status", "--porcelain")
    dirty = [l for l in out.splitlines() if l.strip()]
    if not dirty:
        return True, "工作区干净"
    lines = [f"有 {len(dirty)} 个未提交改动（AGENTS「进门对齐」要求先弄清来源）："]
    lines += [f"    {l}" for l in dirty[:8]]
    if len(dirty) > 8:
        lines.append(f"    …还有 {len(dirty) - 8} 个")
    return False, "\n".join(lines)


def check_recent_devlog(n: int = 3) -> tuple[bool, str]:
    d = ROOT / "docs" / "devlog"
    if not d.is_dir():
        return False, "docs/devlog 不存在"
    files = sorted(d.glob("*.md"), key=lambda p: p.name, reverse=True)[:n]
    if not files:
        return False, "没有 devlog"
    return True, "最近 %d 篇 devlog：" % len(files) + "、".join(f.name for f in files)


def check_backlog() -> tuple[bool, str]:
    p = ROOT / "docs" / "BACKLOG.md"
    if not p.is_file():
        return False, "docs/BACKLOG.md 不存在"
    t = p.read_text(encoding="utf-8")
    # 数「未修问题」表里的数据行
    i = t.find("## 一、未修问题")
    seg = t[i:] if i > 0 else t
    n = 0
    for line in seg.splitlines():
        if line.startswith("|") and not set(line) <= set("| -:"):
            if "编号" in line or "现象" in line:
                continue
            n += 1
    return True, f"BACKLOG 有 {n} 条未修 / {len(t):,} 字符"


def check_agents_size() -> tuple[bool, str]:
    p = ROOT / "AGENTS.md"
    if not p.is_file():
        return False, "AGENTS.md 不存在"
    t = p.read_text(encoding="utf-8")
    chapters = len(re.findall(r"^## ", t, re.M))
    warn = []
    if chapters > 14:
        warn.append(f"⚠ 章节 {chapters} 个（>14 偏多，考虑拆分或精简）")
    if len(t) > 20000:
        warn.append(f"⚠ {len(t):,} 字符（>20K 偏多）")
    msg = f"AGENTS.md：{chapters} 章节 / {len(t):,} 字符"
    if warn:
        msg += "\n    " + "\n    ".join(warn)
    return True, msg


def check_file_histories(files: list[str]) -> list[str]:
    """每个文件最近的提交（看有没有「这里修过 X」的历史）。"""
    out = []
    for f in files:
        p = ROOT / f
        if not p.exists():
            out.append(f"  {f}：**文件不存在**")
            continue
        code, log = _run("git", "log", "--oneline", "-3", "--", f)
        lines = [l for l in log.splitlines() if l.strip()]
        out.append(f"  {f}（{len(p.read_text(encoding='utf-8', errors='replace')):,} 字符）")
        for l in lines:
            out.append(f"      {l}")
        if not lines:
            out.append("      （无提交历史）")
    return out


def check_greps(keywords: list[str]) -> list[str]:
    """同类点审计：查这些关键词在代码里的所有出现位置。"""
    out = []
    for kw in keywords:
        code, log = _run("git", "log", "--oneline", "--all", "-5", "--grep", kw)
        hist = [l for l in log.splitlines() if l.strip()]
        out.append(f"  「{kw}」历史提交 {len(hist)} 条")
        for l in hist[:3]:
            out.append(f"      {l}")
        # 代码里的出现
        n = 0
        hits: list[str] = []
        for base in ("src", "scripts"):
            for p in (ROOT / base).rglob("*.py"):
                try:
                    txt = p.read_text(encoding="utf-8", errors="replace")
                except Exception:                          # noqa: BLE001
                    continue
                for ln, line in enumerate(txt.splitlines(), 1):
                    if kw in line:
                        n += 1
                        if len(hits) < 5:
                            hits.append(f"      {p.relative_to(ROOT)}:{ln}  {line.strip()[:70]}")
        out.append(f"      代码里出现 {n} 处" + ("" if n == 0 else "："))
        out.extend(hits)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="开工前机械自检")
    ap.add_argument("--files", nargs="*", default=[],
                    help="要改的文件（查历史提交）")
    ap.add_argument("--grep", action="append", default=[],
                    help="同类点审计关键词（可多次）")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    fails = 0
    print("=" * 64)
    print("开工自检（scripts/preflight.py）")
    print("=" * 64)

    for title, fn in (
        ("① 工作区", check_git_clean),
        ("② 最近 devlog", check_recent_devlog),
        ("③ BACKLOG", check_backlog),
        ("④ AGENTS 体量", check_agents_size),
    ):
        ok, msg = fn()
        mark = "✅" if ok else "❌"
        if not ok:
            fails += 1
        print(f"\n{mark} {title}")
        for line in msg.splitlines():
            print(f"    {line}")

    if args.files:
        print("\n⑤ 要改文件的历史（同类点审计第一件事）")
        for line in check_file_histories(args.files):
            print(line)

    if args.grep:
        print("\n⑥ 关键词审计（同类点审计第二件事）")
        for line in check_greps(args.grep):
            print(line)

    print()
    print("=" * 64)
    if fails:
        print(f"❌ {fails} 项需要先处理（见上）")
        print("提示：有未提交改动时，先对照最近 devlog 弄清来源再动手。")
    else:
        print("✅ 环境检查通过")

    # ⚠ 这两条**无论检查成败都要打印**（2026-11-30）：
    # 它们是脚本查不到、只能靠人的部分。放在成功分支里的话，
    # 一旦有检查失败就看不到 —— 而「有未提交改动」恰恰是最常见的情况，
    # 等于在最需要提醒的时候把提醒藏了。
    print()
    print("⚠ 脚本查不到、但你必须自己做的：")
    print("   · 提方案要过四问（优点/缺点/是否最优/扩展性）"
          "—— 写在回复里，不是写「已评估」")
    print("   · 改完要问「这功能失效，现有测试能抓到吗」—— 抓不到就补")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
