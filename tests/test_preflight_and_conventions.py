"""preflight 与「约定可验证」的元测试（2026-11-30）。

## 背景

用户反复指出「你为什么不自动遵守约定，每次都要我提醒」。
我自查后的结论：**靠自觉的约定一定会漏**，只有可验证的才可靠。

所以做了 `scripts/preflight.py`（机械自检）。这个测试文件保证：
  ① preflight 真的能发现问题（不是摆设）
  ② 项目约定的关键产物真实存在（devlog/BACKLOG/STATUS 各就各位）
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ROOT / "scripts" / "preflight.py"


def _run(*args: str) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-X", "utf8", str(PREFLIGHT), *args],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def test_preflight_exists():
    assert PREFLIGHT.is_file(), "scripts/preflight.py 不见了"


def test_preflight_runs():
    """能跑起来并输出四个检查项。"""
    code, out = _run()
    for mark in ("① 工作区", "② 最近 devlog", "③ BACKLOG", "④ AGENTS 体量"):
        assert mark in out, f"输出里少了「{mark}」"


def test_preflight_detects_dirty_tree():
    """工作区有未提交改动时必须报 ❌ 并返回非 0。

    ⚠ 这是核心能力：AGENTS「进门对齐」要求「有未提交改动就说明上一位没做完」。
    preflight 若查不出这个，它就只是个摆设。
    用 `--files` 传一个不存在的临时描述不影响；这里靠真实工作区状态判断，
    所以只在**确实有改动时**验证它能报出来（无改动则跳过，避免误判）。
    """
    code, out = _run()
    if "有 1 个未提交改动" in out or "个未提交改动" in out:
        assert code != 0, "报出了未提交改动却返回 0"
        assert "❌" in out
    else:
        assert code == 0, "工作区干净却返回非 0"
        assert "✅ 环境检查通过" in out


def test_preflight_file_history():
    """--files 要能查出该文件最近提交（同类点审计第一件事）。"""
    code, out = _run("--files", "src/xxt/panel_gxks/page.py")
    assert "⑤ 要改文件的历史" in out
    assert "page.py" in out


def test_preflight_grep_audit():
    """--grep 要能查出关键词的历史提交与代码出现（同类点审计第二件事）。"""
    code, out = _run("--grep", "secTableHtml")
    assert "⑥ 关键词审计" in out
    assert "secTableHtml" in out


def test_preflight_admits_limits():
    """输出里要写明「脚本查不到、必须自己做」的部分 —— 防止用户以为全自动了。"""
    code, out = _run()
    assert "四问" in out
    # ⚠ 注意原文是「这功能失效」（不是「这个功能失效」）——
    #   我第一版断言写多了个「个」字，测试假失败。
    assert "这功能失效" in out


# ---------------------------------------------------------------- 约定产物存在性

def test_core_convention_files_exist():
    """约定的四个核心文件必须都在。"""
    for rel in ("AGENTS.md", "STATUS.md", "docs/BACKLOG.md",
                "docs/BACKLOG-archive-index.md"):
        assert (ROOT / rel).is_file(), f"{rel} 不见了"


def test_status_stays_small():
    """STATUS.md 必须 < 5000 字符（AGENTS 定的目标）。"""
    n = len((ROOT / "STATUS.md").read_text(encoding="utf-8"))
    assert n < 5000, f"STATUS.md 已 {n:,} 字符，超过 5K 目标 —— 该归档了"


def test_backlog_recent_fixed_capped():
    """「最近已修」不许超过 10 条（AGENTS 要求满 10 条归档）。"""
    t = (ROOT / "docs" / "BACKLOG.md").read_text(encoding="utf-8")
    i = t.find("## 最近已修")
    assert i > 0, "找不到「最近已修」小节"
    seg = t[i:]
    rows = [l for l in seg.splitlines()
            if l.startswith("|") and not set(l) <= set("| -:")
            and "编号" not in l]
    assert len(rows) <= 10, f"最近已修有 {len(rows)} 条，应 <=10（该归档了）"


def test_agents_has_four_questions():
    """「提方案必须过四问」章节必须真的在 AGENTS.md 里。

    ⚠ 2026-11-30 用户指出：我 11-29 口头答应写进约定但**没写**。
    这条测试防止它再被删掉或从来没写。
    """
    t = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "提方案必须过「四问」" in t
    for kw in ("优点", "缺点", "是否最优", "扩展性"):
        assert kw in t, f"四问里缺「{kw}」"


def test_agents_has_traceability():
    """「改动必须可溯源」（五要素）章节必须存在。"""
    t = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "改动必须可溯源" in t
    for kw in ("原因/问题", "根因", "推进", "效果") if False else ("原因/问题", "根因", "怎么改", "改后效果"):
        assert kw in t, f"五要素里缺「{kw}」"


def test_agents_has_same_point_audit():
    """「同类点审计」章节必须存在。"""
    t = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "同类点审计" in t
