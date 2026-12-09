"""练习完成后回写节列表（2026-12-08 用户要求）。

## 用户原话

> 「做完一次练习之后，在学习进度已完成列表中没有马上更新。不方便查看，
>   有没有更好的优化方案」
> 「我们的数据不是应该和平台的页面的数据一致吗，真实要从平台得到数据，
>   我们才能后续操作，如果只是纯本地，那如果和平台不一致，意义不大」

## 设计要点

1. **数据必须来自平台判分页**（`got_score` / `total_score`），不做本地推测。
   `parse_review_online` 有三重校验，校验不过根本走不到回写。
2. **判分页没给得分就不写** —— 宁可空着也不写假数据。
3. 只存**最近一次**，不存历史（历史在题库 `gx_q_imports.raw_json`）。
4. 回写失败不影响练习结果（只打警告）。
5. 面板靠 4 秒轮询自动发现 `read_at` 变化 → 无需手动刷新。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from xxt.adapters.gxks import sections_cache  # noqa: E402

WORK_SRC = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")
PAGE_SRC = (ROOT / "src" / "xxt" / "panel_gxks" / "page.py").read_text(encoding="utf-8")
CACHE_SRC = (ROOT / "src" / "xxt" / "adapters" / "gxks"
             / "sections_cache.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 缓存层

def test_update_row_accepts_attempt_fields():
    """update_row 要接受 4 个练习记录参数。"""
    for kw in ("attempt_count", "attempt_last_at",
               "attempt_score", "attempt_max_score"):
        assert kw in CACHE_SRC, f"update_row 缺参数 {kw}"


def _make_cache(tmp_path: Path, rows: list[dict]) -> Path:
    p = tmp_path / "sections_甲_32.json"
    p.write_text(json.dumps({"ok": True, "label": "甲", "read_at": "",
                             "course": "32", "rows": rows, "summary": {}},
                            ensure_ascii=False), encoding="utf-8")
    return p


def test_update_row_writes_attempt_fields(tmp_path):
    """回写后字段真的落到缓存文件里。"""
    sid = "1315"
    p = _make_cache(tmp_path, [{
        "idx": 0, "name": "4.4 信息化战争", "platform_chapter_id": sid,
        "required_minutes": 48, "done_minutes": 48, "state": "done",
        "state_text": "", "practice_locked": False, "done_on_platform": True,
        "category": "军事理论", "practice_ready": True,
    }])
    ok = sections_cache.update_row(
        tmp_path, "甲", "32", sid,
        attempt_count=1, attempt_last_at="2026-12-08 22:32:26",
        attempt_score=100.0, attempt_max_score=100.0)
    assert ok is True
    data = json.loads(p.read_text(encoding="utf-8"))
    row = data["rows"][0]
    assert row["attempt_count"] == 1
    assert row["attempt_last_at"] == "2026-12-08 22:32:26"
    assert row["attempt_score"] == 100.0
    assert row["attempt_max_score"] == 100.0


def test_update_row_no_attempt_fields_when_not_passed(tmp_path):
    """不传这些参数时不许凭空写字段（向后兼容：刷课脚本的调用不受影响）。"""
    sid = "1315"
    p = _make_cache(tmp_path, [{
        "idx": 0, "name": "X", "platform_chapter_id": sid,
        "required_minutes": 48, "done_minutes": 48, "state": "done",
        "state_text": "", "practice_locked": False, "done_on_platform": True,
        "category": "", "practice_ready": True,
    }])
    sections_cache.update_row(tmp_path, "甲", "32", sid, done_minutes=48)
    row = json.loads(p.read_text(encoding="utf-8"))["rows"][0]
    assert "attempt_count" not in row
    assert "attempt_score" not in row


# ---------------------------------------------------------------- 回写函数

def test_record_function_exists_and_is_called_twice():
    """两个入库点（自动 / 手动确认）都要调回写。"""
    assert "def _record_attempt_to_sections(" in WORK_SRC
    n = WORK_SRC.count("_record_attempt_to_sections(settings")
    assert n == 2, f"应有两个调用点，实际 {n}"


def test_record_requires_platform_score():
    """判分页没给得分 -> 不写（宁可空着也不写假数据）。"""
    seg = WORK_SRC.split("def _record_attempt_to_sections", 1)[1].split("\ndef ", 1)[0]
    assert "got_score" in seg and "total_score" in seg
    assert "if got is None or total is None" in seg
    assert "return False" in seg


def test_record_is_failure_tolerant():
    """回写失败不影响练习结果（练习做完就是做完了）。"""
    seg = WORK_SRC.split("def _record_attempt_to_sections", 1)[1].split("\ndef ", 1)[0]
    assert "except Exception" in seg
    # 失败时只打印警告，不抛
    assert "[WARN]" in seg


def test_record_stores_latest_only():
    """只存最近一次，不追加历史（防缓存无限增长）。"""
    seg = WORK_SRC.split("def _record_attempt_to_sections", 1)[1].split("\ndef ", 1)[0]
    assert "prev + 1" in seg          # 次数累加
    assert "attempt_score=float(got)" in seg   # 覆盖写，不是 append


# ---------------------------------------------------------------- 前端

def test_frontend_shows_score():
    """前端要显示「已做 N 次 · X/Y 分」。"""
    assert "attempt_score" in PAGE_SRC
    assert "attempt_max_score" in PAGE_SRC
    assert "分" in PAGE_SRC


def test_frontend_row_highlight():
    """整行高亮用独立 class s-tried（不与 s-done 混为一谈）。"""
    assert "s-tried" in PAGE_SRC
    assert "tr.s-tried{background:" in PAGE_SRC
    # 必须是独立维度：done 与 tried 可同时成立
    seg = PAGE_SRC.split("function secRowClass", 1)[1].split("\n}", 1)[0]
    assert "s-tried" in seg
    assert 'return "s-done" + tried' in seg


def test_frontend_uses_existing_numv():
    """用页面已有的 numv()，不许自己造一个未定义的函数。

    ⚠ 我第一版写了 `N(...)`，页面里根本没这个函数 —— 会 ReferenceError，
    整个列表渲染失败（2026-11-30 刚踩过同类的 state 坑）。
    """
    assert "numv(gotScore)" in PAGE_SRC
    # numv 确实有定义
    assert "const numv =" in PAGE_SRC


# ---------------------------------------------------------------- 列宽控制（2026-12-09）

def test_practice_tag_is_short():
    """练习列标签必须短 —— 长标签会把「已完成」表格撑出横滑条。

    ⚠ 2026-12-09 实测：`已做 1 次 · 100/100 分` 约 170px，
    加上「可重做」「#id」合计约 273px，4 列整行约 663px，
    而容器约 550px -> **溢出 60px -> 水平滚动条**。
    缩成 `已做·100分` 后整行约 451px，余量约 99px。
    """
    # 标签里只允许「已做」+ 分数，不许出现「次」「可重做」「#」
    assert "已做" in PAGE_SRC
    assert '"已做" + scoreTxt' in PAGE_SRC or "已做' + scoreTxt" in PAGE_SRC or "'已做' + scoreTxt" in PAGE_SRC
    # 完整信息必须还在 title 里（信息不丢）
    assert "本账号已提交过" in PAGE_SRC
    assert "练习号 #" in PAGE_SRC


def test_no_redundant_tags_when_done():
    """做过练习的行不再拼「可重做」和「#id」—— 信息已在 title 里。

    这两个元素约 110px，是练习列撑宽的另一半来源。
    """
    i = PAGE_SRC.find("if (row.practice_ready)")
    seg = PAGE_SRC[i:i + 700]
    # ⚠ 2026-12-09：返回值现在带 `tail`（已完成区的「做练习」按钮），
    # 所以断言从 `return didTag` 改成 `return (didTag || ...) + tail`。
    assert "return (didTag ||" in seg, (
        "做过练习时应返回短标签（不再拼「可重做」和 #id）")
    assert "可重做" in seg, "找不到「可重做」兜底标签"


def test_cell_padding_is_compact():
    """节表格单元格左右 padding 必须是 6px（原 10px），4 列省 32px。

    纵向保持 7px —— 行高不变，不制造「行距忽高忽低」（这是历史踩过的坑）。
    """
    assert "padding:7px 6px" in PAGE_SRC.replace(" ", "") or \
           "padding:7px 6px" in PAGE_SRC
    # 不许改回 10px
    assert "details.blk>.body th,details.blk>.body td{vertical-align:middle;padding:7px 10px}" not in PAGE_SRC
