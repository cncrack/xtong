"""loading 超时要主动重载（2026-11-30 加）。

## 实拍（2026-11-29 23:56）

    23:56:32  rebuild                      ← 媒体重建
    23:56:32  tick 视频 0s · 页面计时 0 秒   ← 重建后归零
    23:57:02  loading                      ← 之后连续 9 次 loading
    ...       位置卡在 2592 不动 5 分钟
    00:01:10  unknown                      ← 播放帧彻底消失

`plan_action("loading")` 原来一律返回 `wait`（干等，本意「还没加载完别急」）。
**但加载失败时它也一直等** —— 白等 5 分钟。

现在：loading 连续超过 `LOADING_TIMEOUT_SECONDS`（90s）就重载，
与 `rebuild`/`stalled` 共用同一套「重载 + 冷却 + 次数上限」，不会重载风暴。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from xxt.adapters.gxks import driver as d  # noqa: E402


def test_timeout_constant_exists():
    assert hasattr(d, "LOADING_TIMEOUT_SECONDS")
    # 正常从 loading 到有画面 10~30 秒；90 秒是 3 倍余量
    assert 60 <= d.LOADING_TIMEOUT_SECONDS <= 120


def test_short_loading_waits():
    """正常加载范围内不重载（否则会频繁重载）。"""
    assert d.plan_action("loading", loading_seconds=10) == "wait"
    assert d.plan_action("loading", loading_seconds=80) == "wait"


def test_long_loading_reloads():
    """超时就重载 —— 这是本次修复的核心。"""
    assert d.plan_action("loading", loading_seconds=100) == "reload"


def test_loading_respects_cooldown():
    """刚重载过就等等，防重载风暴。"""
    assert d.plan_action("loading", loading_seconds=200,
                         seconds_since_reload=30) == "wait"


def test_loading_respects_max_recoveries():
    """重载次数用尽就 escalate，不死循环。"""
    assert d.plan_action("loading", loading_seconds=200,
                         reloads=d.MAX_RECOVERIES_PER_SECTION) == "escalate"


def test_backward_compatible():
    """不传 loading_seconds 时行为与从前一致（返回 wait）。"""
    assert d.plan_action("loading") == "wait"


def test_other_states_unaffected():
    """其他状态的判定不许被这次改动影响。"""
    assert d.plan_action("ok") == "none"
    assert d.plan_action("paused") == "play"
    assert d.plan_action("hidden") == "foreground"
    assert d.plan_action("stalled") == "reload"
    assert d.plan_action("rebuild") == "reload"
    assert d.plan_action("ended") == "escalate"
    assert d.plan_action("unknown") == "wait"


def test_watch_tracks_loading_since():
    """watch() 要真的统计 loading 时长并传给 plan_action。"""
    src = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "adapters"
           / "gxks" / "driver.py").read_text(encoding="utf-8")
    assert "loading_since" in src
    assert "loading_seconds=loading_seconds" in src
