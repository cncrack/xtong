"""补播必须先清续播 cookie（2026-11-29 查实的根因）。

## 现象与根因

`5.2 信息化作战平台`（节 1319）：视频 3715 秒，平台只记 10 分钟，要求 52 分钟。
补播后**一开就 ended**，学时永远补不上。

根因（`docs/gxks/gaoxiaokaoshi.md` §2.10 第 7/16 条实测）：
**续播点写在浏览器 cookie 里，键名就是节 ID，值 = 当前秒**，
`setTimes()` 每秒刷新，有效期 10 天；进页时 `myload()` 首次 play 会读它并
`player.seek()`。所以 `reload_player()` 重载后页面立刻 seek 回结尾。

历史证据（`gxks-study-test-20261128-210742.log`）：
    01:23:55  replay_short 第 1/1 次补播
    01:24:00  tick 视频 3714/3715s · 页面计时 0 秒

## 修法

补播改用 `replay_from_start()` = 先 `clear_resume_cookie(节ID)` 再 `reload_player()`。
**重建恢复仍用裸 `reload_player()`** —— 那种场景要从原位置续播，不能清 cookie。
"""

from __future__ import annotations

from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "adapters"
       / "gxks" / "driver.py").read_text(encoding="utf-8")


def test_has_clear_resume_cookie():
    assert "def clear_resume_cookie(" in SRC


def test_has_replay_from_start():
    assert "def replay_from_start(" in SRC


def test_replay_clears_cookie_before_reload():
    """replay_from_start 里必须先清 cookie，再重载。

    ⚠ 必须从**函数体**（跳过 docstring）里比位置 —— docstring 里也会出现
    `reload_player()` 字样，直接 index 会定位到文档字符串里去。
    """
    seg = SRC.split("def replay_from_start(", 1)[1].split("def ", 1)[0]
    assert "clear_resume_cookie(" in seg
    assert "reload_player()" in seg
    # 取 docstring 结束（最后一个三引号）之后的代码体
    body = seg.split(chr(34) * 3)[-1]
    assert "clear_resume_cookie(" in body
    assert "reload_player()" in body
    assert body.index("clear_resume_cookie(") < body.index("reload_player()"), (
        "必须**先清 cookie 再重载**，否则重载后又 seek 回结尾")


def test_replay_uses_precise_cookie_delete():
    """必须用 clear_cookies(name=...) 精准删，不许全量重写（会丢登录态）。"""
    seg = SRC.split("def clear_resume_cookie(", 1)[1].split("def ", 1)[0]
    assert "clear_cookies(name=" in seg
    # 禁止「读出全部→过滤→写回」这种危险写法
    assert "add_cookies(" not in seg


def test_cookie_delete_failure_does_not_raise():
    """清 cookie 失败不该让整节崩掉（补播是补救措施）。"""
    seg = SRC.split("def clear_resume_cookie(", 1)[1].split("def ", 1)[0]
    assert "except Exception" in seg
    assert "return False" in seg


def test_replay_call_site_uses_replay_from_start():
    """补播那个调用点必须用 replay_from_start，不能退回裸 reload_player。"""
    # 补播块里有 replay_short 事件，它后面紧跟的应该是 replay_from_start
    seg = SRC.split('emit("replay_short"', 1)[1][:900]
    assert "replay_from_start(" in seg, "补播调用点又退回裸 reload_player 了"


def test_rebuild_recovery_still_uses_plain_reload():
    """重建恢复必须仍用裸 reload_player（要从原位置续播，不能清 cookie）。"""
    # 找「重建恢复」那处：它在 watch 循环里 state == rebuild 分支
    seg = SRC.split('state == "rebuild"', 1)[1][:1200] if 'state == "rebuild"' in SRC else ""
    if seg:
        assert "replay_from_start" not in seg, (
            "重建恢复不该清 cookie —— 那会丢掉续播点，从 0 重放")
