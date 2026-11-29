"""开节时若续播点在结尾，要先清 cookie（2026-11-29 方案 A）。

## 现象（用户 19:41 实拍）

「播放器开始就是暂停的，没有实际在播放」。探针实测：

    t=3715 d=3715  paused=true  ended=true  m_time=1  readyState=4

视频**一打开就在结尾** → 立刻 ended → 画面不动、学时不动。

## 根因

上次播到 3715（结尾）但学时只记 32/52，续播 cookie 记着 3715，
进页时 `myload()` seek 回去（`gaoxiaokaoshi.md` §2.10 第 7/16 条）。

## 为什么不能「每次都清」

正常续播是**有用的**：62 分钟的节昨天学了 30 分钟，今天该从 30 分继续。
无脑清会让每节都从 0 重播，白耗几十分钟。

所以只在「**已经播完**」时清：`point >= duration - 10`。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from xxt.adapters.gxks.driver import GxksDriver  # noqa: E402


class _Ctx:
    def __init__(self, cookies):
        self._c = cookies
        self.deleted: list[str] = []

    def cookies(self):
        return self._c

    def clear_cookies(self, **kw):
        self.deleted.append(kw.get("name"))


class _Page:
    def __init__(self, cookies):
        self.context = _Ctx(cookies)


class _Drv:
    resume_point = GxksDriver.resume_point
    clear_resume_cookie = GxksDriver.clear_resume_cookie
    clear_resume_cookie_if_at_end = GxksDriver.clear_resume_cookie_if_at_end


def _drv(cookies, duration):
    d = _Drv()
    d.page = _Page(cookies)
    d._last_duration = duration
    return d


def test_end_of_video_clears_cookie():
    """续播点在结尾 → 清掉（否则一开就 ended）。"""
    d = _drv([{"name": "1319", "value": "3715"}], 3715)
    assert d.clear_resume_cookie_if_at_end("1319") is True


def test_midway_keeps_cookie():
    """学到一半 → **不清**，正常续播。"""
    d = _drv([{"name": "1319", "value": "1000"}], 3715)
    assert d.clear_resume_cookie_if_at_end("1319") is False


def test_no_cookie_is_noop():
    d = _drv([], 3715)
    assert d.clear_resume_cookie_if_at_end("1319") is False


def test_unknown_duration_uses_conservative_threshold():
    """不知道总长时：位置 > 1 小时才判「已到结尾」。"""
    d = _drv([{"name": "1319", "value": "3715"}], None)
    assert d.clear_resume_cookie_if_at_end("1319") is True
    d2 = _drv([{"name": "1319", "value": "600"}], None)
    assert d2.clear_resume_cookie_if_at_end("1319") is False


def test_tolerance_within_10s():
    """结尾 10 秒内都算「已播完」。"""
    d = _drv([{"name": "1319", "value": "3706"}], 3715)   # 差 9 秒
    assert d.clear_resume_cookie_if_at_end("1319") is True
    d2 = _drv([{"name": "1319", "value": "3700"}], 3715)  # 差 15 秒
    assert d2.clear_resume_cookie_if_at_end("1319") is False


def test_only_clears_that_section_cookie():
    """只删该节的 cookie，别的不许动（登录态在里面）。"""
    d = _drv([{"name": "1319", "value": "3715"},
              {"name": ".ASPXAUTH", "value": "abc"}], 3715)
    d.clear_resume_cookie_if_at_end("1319")
    assert d.page.context.deleted == ["1319"]


def test_open_section_clears_before_clicking():
    """open_section 必须在点「开始学习」**之前**清 cookie。

    ⚠ 前三版都用源码字符串定位，全被 docstring / JS 字符串里的 `showframe`
    干扰了（那两处都是字符串，不是真实调用）。改成**行为验证**：
    用假 frame / 假 page 跑一次 `open_section()`，记录调用顺序。
    """
    calls: list[str] = []

    class _Frame:
        def evaluate(self, script, arg=None):
            calls.append("showframe_click")
            return True

    class _ListFrame:
        def evaluate(self, script, arg=None):
            calls.append("list_evaluate")
            return True

    class _Drv2(_Drv):
        resume_point = GxksDriver.resume_point
        clear_resume_cookie = GxksDriver.clear_resume_cookie
        clear_resume_cookie_if_at_end = GxksDriver.clear_resume_cookie_if_at_end
        open_section = GxksDriver.open_section

        def list_frame(self):
            return _ListFrame()

        def sample_player(self):
            return {"d": 3715}

        def player_frame(self):
            return _Frame()

        def clear_resume_cookie_if_at_end(self, sid):     # 记录被调用
            calls.append("clear_if_at_end")
            return True

    d = _Drv2()
    d.page = _Page([{"name": "1319", "value": "3715"}])
    d._last_duration = 3715
    d.page.wait_for_timeout = lambda ms: None
    d.open_section("1319")

    assert "clear_if_at_end" in calls, "open_section 没调 clear_resume_cookie_if_at_end"
    assert "list_evaluate" in calls, "没去列表点开始学习"
    assert calls.index("clear_if_at_end") < calls.index("list_evaluate"), (
        "必须先清 cookie 再点「开始学习」，否则页面已经 seek 到结尾了")
