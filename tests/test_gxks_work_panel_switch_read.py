"""`gxks_work.py` 读面板 `auto_submit` 开关 —— 路径与容错。

## 2026-12-10 修的真 bug

脚本里原来写 `_gps.load(_db_path(settings))`，而 `_db_path` 是 **app.py**
里的函数，`gxks_work.py` 既没定义也没导入 → 一执行就 `NameError` →
被 `except Exception: pass` **静默吞掉** → `_db_auto = None` →
**面板存的开关永远读不到，静默回落到 toml（默认 False）**。

表现：用户在面板勾了「自动交卷」、保存也说成功，做练习却不自动交。

## 三条约定（钉死，防止再犯）

1. **不用别的模块的私有函数**：db 路径用本文件已有的 `settings.data_dir` 构造
2. **失败要留痕迹**：`except` 里必须打印警告，不许静默吞错
3. **读取逻辑必须真的能读到值**（端到端验证，不只检查代码结构）
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")


def _read_block() -> str:
    """取出「读面板 auto_submit」那段（try..except..if）。"""
    i = WORK.find("_db_auto = _gps.load(")
    assert i > 0, "找不到读取 auto_submit 的代码"
    start = WORK.rfind("\n", 0, i) + 1
    # 往前找到 try:
    j = start
    while j > 0:
        if WORK[j:].startswith("try:"):
            break
        j -= 1
    return WORK[j:WORK.find("if mode ==", i)]


def test_no_foreign_private_function_call():
    """⚠ **不能调用别的模块的私有函数**。

    `_db_path` 在 app.py 里，gxks_work.py 没有它 —— 调用会 NameError。
    只检查「代码行」，注释里提到不算。
    """
    # 去掉注释行再查
    code_lines = [l for l in WORK.split(chr(10))
                  if not l.strip().startswith("#")]
    for l in code_lines:
        assert "_db_path(" not in l, (
            "gxks_work.py 调用了 app.py 的私有函数 _db_path —— 会 NameError")


def test_uses_settings_data_dir_for_db_path():
    """db 路径必须用本文件已有的 `settings.data_dir` 构造（与面板同一个库）。"""
    assert 'settings.data_dir / "gxks_questions.db"' in WORK


def test_failure_is_logged_not_swallowed():
    """⚠ 失败必须留痕迹 —— 静默吞错会让「改了没效果」无从排查。"""
    block = _read_block()
    assert "except Exception" in block
    assert "[WARN]" in block, "except 里必须打印警告"
    assert "回落到配置值" in block


def test_read_block_structure():
    """结构：try 读 -> except 打警告 -> if 有值就用。"""
    block = _read_block()
    assert "try:" in block
    assert "except Exception" in block
    assert "_db_auto = None" in block
    assert "if _db_auto is not None:" in block
    assert "do_submit = bool(_db_auto)" in block


def test_read_block_uses_gps_load():
    """必须通过 gxks_panel_settings.load 读（与面板同一套存储层）。"""
    block = _read_block()
    assert "gxks_panel_settings" in block
    assert ".load(" in block
    assert ".get(\"auto_submit\")" in block


def test_comment_explains_the_bug():
    """注释里要留错误假设的痕迹（AGENTS：删掉错误假设 = 下次再犯）。"""
    assert "_db_path" in WORK
    assert "NameError" in WORK or "静默" in WORK
