"""UI 层提前拦截「同账号看视频时做练习」（2026-11-29）。

用户原话：「一个账号是不能启动 2 个进程，一个看视频，一个来学习的」。

后端已加账号锁（`gxks_work.py` 拿 `locks`），但**点了才被拒**体验不好。
这里提前把按钮置灰并说明原因。

⚠ 双保险：UI 只是提示，**真正拦截仍靠后端锁**（用户可能绕过界面）。
"""

from __future__ import annotations

from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "panel_gxks"
        / "page.py").read_text(encoding="utf-8")


def test_work_button_disabled_when_studying():
    assert "const studying = " in PAGE
    assert 'j.kind === "study"' in PAGE


def test_disabled_button_explains_why():
    """置灰必须说原因，不能只是变灰。"""
    seg = PAGE.split("const studying = ", 1)[1][:900]
    assert "该账号正在看视频" in seg
    assert "同账号不能同时看视频 + 做练习" in seg


def test_uses_page_global_label_not_guessed_name():
    """判据要用页面里真实存在的全局 `LABEL`，不能用猜的变量名。

    ⚠ 我第一版写成 `SEC_LABEL`（不存在）—— 那样每次渲染都会 ReferenceError，
    整块节列表渲染崩掉。用 `typeof` 兜一层防将来改名。
    """
    seg = PAGE.split("const ownerLabel = ", 1)[1][:200]
    assert "typeof LABEL" in seg
    assert "SEC_LABEL" not in PAGE, "不能引用不存在的变量"


def test_backend_lock_still_the_real_gate():
    """后端锁必须仍在（UI 只是提示，可被绕过）。"""
    work = (Path(__file__).resolve().parents[1] / "scripts" / "gxks_work.py").read_text(
        encoding="utf-8")
    assert "glocks.acquire(" in work
