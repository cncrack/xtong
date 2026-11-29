"""勾选 1 个账号时，单账号按钮必须操作它（2026-11-30 用户实拍）。

## 用户原话

「我选择的是 TEST 账号，点击登录，怎么是把第一个账号林鑫阳登陆呢」

## 根因：面板有**两套「选择」**，用户以为是同一个

| 概念 | 变量 | 谁在用 |
|---|---|---|
| 勾选（复选框）| `SEL`（Set）| **只**喂给批量操作 |
| 当前选中（点账号行）| `LABEL` | 单账号按钮（启动/停止/检查/恢复/重登）|

用户勾了 `test` 但没点账号行 → `LABEL` 还是 `default`
→ `browserLabel()` 返回 `default` → 启动的是 9222。

**操作记录实证**：
`2026-11-30 00:14:28 | default | browser-start | 面板启动 Chrome（端口 9222）`

## 修法

`browserLabel()` 加一层：**勾选恰好 1 个时优先用它**。
勾 0 个 / 勾 ≥2 个保持原行为（多账号该走批量按钮，不该擅自挑一个）。
"""

from __future__ import annotations

from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "panel_gxks"
        / "page.py").read_text(encoding="utf-8")


def test_browser_label_prefers_single_selection():
    """勾 1 个时，browserLabel() 必须返回它，而不是 LABEL。"""
    start = PAGE.index("function browserLabel()")
    nxt = PAGE.find("\nfunction ", start + 10)
    body = PAGE[start:nxt if nxt > 0 else len(PAGE)]
    assert "SEL.size === 1" in body
    assert "[...SEL][0]" in body


def test_browser_label_falls_back_to_original():
    """勾 0 个或 ≥2 个时，回退到 HOVER_LABEL || LABEL（原行为）。"""
    start = PAGE.index("function browserLabel()")
    nxt = PAGE.find("\nfunction ", start + 10)
    body = PAGE[start:nxt if nxt > 0 else len(PAGE)]
    assert "HOVER_LABEL || LABEL" in body


def test_button_shows_account_name():
    """方案 B：单账号时按钮文案要带账号名，不能只写「启动并登录」。"""
    assert '"启动 " + oneName' in PAGE
    assert "const oneSel = SEL.size === 1" in PAGE


def test_button_shows_port():
    """还要带端口，这样 9222/9233 一眼能分辨。"""
    assert "onePort" in PAGE
    assert '（端口 ' in PAGE or "（端口" in PAGE


def test_all_single_account_buttons_use_browser_label():
    """所有单账号按钮都必须走 browserLabel()，不许直接用 LABEL。

    ⚠ 若某个按钮直接用 `LABEL`，勾选方式下它还是会操作错账号。
    """
    for api in ("/api/browser/start", "/api/session/check",
                "/api/session/restore", "/api/session/relogin"):
        idx = PAGE.find(api)
        assert idx > 0, f"找不到 {api}"
        # 该调用行附近应有 browserLabel
        line_start = PAGE.rfind("\n", 0, idx)
        line_end = PAGE.find("\n", idx)
        line = PAGE[line_start:line_end]
        assert "browserLabel()" in line or "who" in line, (
            f"{api} 调用没有走 browserLabel(): {line.strip()[:80]}")
