"""补播策略（2026-11-29 用户拍板）：上限 3 次 + **1 次没涨就停**。

## 历史背景（为什么原来是 1 次 / 5 分钟）

`MAX_REPLAYS_PER_SECTION=1`、`REPLAY_WINDOW_SECONDS=300` 的依据是 **C11 场景**：
用户 2026-10-29 要求「已完成学时要比要求多一点，不能刚刚好」，因为
**最后那一分钟的 `updateTime` 碰上 503/断网就不入账**，需要补播补回 1~2 分钟。
**补 1~2 分钟，补 1 次、盯 5 分钟完全够。**

## 为什么要改（2026-11-29）

遇到节 1319：视频 62 分钟、要求 52、平台只记 10 —— 差 42 分钟，补 1 次远不够。
用户同意放宽到 3 次 / 10 分钟，**但要求「补播 1 次没涨就要查原因」**：
不要等 2 次才停，涨 0 立刻停并报 `replay_no_gain`。
"""

from __future__ import annotations

import re
from pathlib import Path

DRIVER = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "adapters"
          / "gxks" / "driver.py").read_text(encoding="utf-8")


def test_max_replays_is_three():
    m = re.search(r"MAX_REPLAYS_PER_SECTION\s*=\s*(\d+)", DRIVER)
    assert m, "找不到 MAX_REPLAYS_PER_SECTION"
    assert int(m.group(1)) == 3, f"应为 3，实际 {m.group(1)}"


def test_replay_window_stays_300():
    """窗口**保持 300**（方案 A）。

    我一度想放到 600，但和总闸约束冲突：
      `test_constant_exists_and_reasonable` 同时要求
        ① 总闸 > 等待期 + 一个窗口（否则补播没跑完就被砍）
        ② 总闸 < 1800（单节不该被无限拖住）
      窗口 600 + 次数 3 → 总闸要 2160，破了 ②。
    改用「靠次数补」：3 次 × 5 分钟 = 15 分钟观察期，总闸 1260（21 分钟）。
    """
    m = re.search(r"REPLAY_WINDOW_SECONDS\s*=\s*(\d+)", DRIVER)
    assert m, "找不到 REPLAY_WINDOW_SECONDS"
    assert int(m.group(1)) == 300, f"应为 300，实际 {m.group(1)}"


def test_ended_total_cap_satisfies_both_constraints():
    """总闸必须同时满足两条：> 等待期+窗口，且 < 1800。"""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from xxt.adapters.gxks import driver as d
    assert d.ENDED_TOTAL_MAX_SECONDS > d.ENDED_SETTLE_SECONDS + d.REPLAY_WINDOW_SECONDS
    assert d.ENDED_TOTAL_MAX_SECONDS < 1800
    # 方案 A 的具体值
    assert d.ENDED_TOTAL_MAX_SECONDS == 1260.0


def test_replay_before_initialized():
    """必须预置，否则 fresh 回读块先走到会 UnboundLocalError。"""
    seg = DRIVER.split("def watch(", 1)[1][:3000]
    assert "replay_before: int | None = None" in seg


def test_stops_when_gain_is_zero():
    """补播后涨 0 要立刻返回 escalate(replay_no_gain)，不是等满 240 秒。"""
    assert "replay_ineffective" in DRIVER
    assert '"reason": "replay_no_gain"' in DRIVER


def test_records_before_value():
    """补播前要记下学时，否则没法比对。"""
    assert 'replay_before = (last_row or {}).get("done_minutes")' in DRIVER


def test_includes_before_in_event():
    """replay_short 事件带 before，便于日志核对。"""
    seg = DRIVER.split('emit("replay_short"', 1)[1][:200]
    assert "before=replay_before" in seg
