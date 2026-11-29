"""高校考试网播放驱动（T3-b）：进入节 / 保活 / 重建恢复 / 回读达标 / 切下一节。

分层（PLAN-GXKS §11.2、§11.14）：

- **上半部分是纯判定函数**：吃 dict / 数字，返回动作与理由，可离线单测；
- **下半部分 `GxksDriver` 是薄壳**：只做 Playwright 调用，一个方法只做一件事，
  所有平台常量来自 `selectors.py`。

三条实测约束（改这里之前先看 `docs/gxks/`）：

1. 页面计时是**墙钟**（`m_time` 每秒 +1，不读 `currentTime`）⇒ 页面秒表**不能**当进度；
2. 完成判定只认**列表回读**：状态文案「已完成」为准，分钟数只作辅助（实测出现过 42/42 仍「学习中」）；
3. **媒体重建后服务端会停止记账**（Q13：重建后 5 分钟上报照发、列表 0 增长）⇒
   恢复手段是**重载播放页开新会话**，而不是继续挂着等它自己好。
"""

from __future__ import annotations

import math
import re
import time
from typing import Any
from urllib.parse import urlparse

from . import listparse, selectors

_LOGIN_PATHS = {urlparse(p).path.lower() for p in selectors.LOGIN_PAGES}

# ---------------------------------------------------------------- 判定阈值

REBUILD_BACKSTEP_SECONDS = 5      # t 比上一次回退超过 5 秒 → 视为媒体重建
STALL_MIN_ELAPSED = 30            # 至少观察 30 秒才判“卡顿”，避免抖动误判
STALL_LAG_SECONDS = 10            # 播放位置落后实时超过 10 秒 → 判卡顿（实测卡顿时 30 秒只走 15 秒）
RELOAD_COOLDOWN_SECONDS = 180     # 两次重载之间至少隔 3 分钟，防重载风暴
MAX_RECOVERIES_PER_SECTION = 6    # 单节重载上限，超了转人工
MAX_PAUSE_RECOVERIES = 3          # 同一节反复被判 paused 时最多拉回几次（C2：不能无限 play）
#: `no_report` 的**最小**阈值（秒）。真实阈值按观察到的上报间隔自适应，
#: 见 `report_stale_threshold()`。
#:
#: ## 为什么不能写死（2026-11-28 实测）
#:
#: 2026-10-29 定 75 秒时依据是：1.2 跑到 clock=2166s 时 updates=36
#: （2166/60≈36）⇒ 上报约 60 秒一次。当天的日志也证实了：
#:   11-08 下午 平均 69.8 秒；11-08 晚 平均 61.0 秒 —— 75 秒阈值合适。
#:
#: 但 11-28 同一账号同一平台，实测平均 **119.3 秒**（103~133 秒）：
#:   14:29:48 updates=1 -> 14:31:48 updates=2 -> 14:34:01 updates=3
#: 于是每 75 秒必然假报一次「学时没在入账」，而同期本节学时 0→4→10→14→20
#: （注意：progress 里是**本节** done_minutes/required_minutes，不是节数）。
#:
#: 平台的上报节奏会变（片长、清晰度、服务端策略都可能影响），写死要么误报、
#: 要么迟钝。所以改成：**看到几次上报之后，按最大间隔的 2.5 倍当阈值**；
#: 还没观察到就退回这个最小值（保守，保持 10-29 的行为）。
NO_REPORT_MIN_SECONDS = 75

#: 自适应阈值的上限：再慢也不该等到 10 分钟才提示。
NO_REPORT_MAX_SECONDS = 600

#: 观察窗口：只用最近这么多次上报间隔来估，避免早期抖动永久抬高阈值。
NO_REPORT_INTERVAL_SAMPLES = 5

#: 启动阶段（还没见过第一次上报）的阈值上限。见 `report_stale_threshold`。
#: 实测 11-28 首次上报要 120 秒，所以这个上限必须 > 120，否则一开始就假警。
NO_REPORT_BOOTSTRAP_MAX_SECONDS = 240


def report_stale_threshold(intervals: list[float], *,
                           started_at: float | None = None,
                           now: float | None = None) -> float:
    """按**已观察到的上报间隔**算出「多久没新上报才算可疑」。

    - 有样本   → 取最近 `NO_REPORT_INTERVAL_SAMPLES` 个的最大值 × 2.5，
                 并夹在 [MIN, MAX] 之间
    - 无样本（还没见过一次上报）→ **按已等时长渐进放宽**：
      `max(MIN, 已等时长 × 1.5)`，封顶 `NO_REPORT_BOOTSTRAP_MAX_SECONDS`。
      这样即使这一节第一次上报就要 120 秒，也不会在第 75 秒就假警；
      而如果真的完全没上报，最多等到 bootstrap 上限也就报了。

    ## 为什么要「渐进放宽」而不是直接给个大值

    直接给 300 秒会让 60 秒节奏的场景迟钝 5 倍（真断网 5 分钟才发现）。
    渐进则相反：等得越久阈值越大，**"确实异常"仍会被抓住**，
    只是不会在「人家正常慢」的节奏上乱叫。

    为什么是 2.5 倍：正常抖动（实测有 60/65/73、120/133 这种）不该触发；
    而真断网后上报会**完全停住**，2.5 倍足够把「抖动」和「真断」分开。
    """
    if not intervals:
        # 启动阶段：还没见过任何上报 —— 不能硬套 75 秒（平台可能本来就是 120 秒一次）。
        # 用「已经等了多久」渐进放宽，避免"第一次上报都没到就喊断网"。
        if started_at is not None and now is not None:
            waited = max(0.0, float(now) - float(started_at))
            return float(min(NO_REPORT_BOOTSTRAP_MAX_SECONDS,
                             max(NO_REPORT_MIN_SECONDS, waited * 1.5)))
        return float(NO_REPORT_MIN_SECONDS)
    recent = list(intervals)[-NO_REPORT_INTERVAL_SAMPLES:]
    baseline = max(float(x) for x in recent)
    threshold = baseline * 2.5
    return float(min(NO_REPORT_MAX_SECONDS,
                     max(NO_REPORT_MIN_SECONDS, threshold)))
OVERRUN_MARGIN_MINUTES = 2        # 达标不能“刚刚好”：学时 ≥ 要求 + 本余量 才停（C11）
#: 视频播完还差学时 → 重播补足，最多补播几次（Q26）。
#:
#: ⚠ 2026-11-29 用户要求 1 → **3**。
#: 原值 1 的依据是 C11 场景（补最后丢的 1~2 分钟），那种情况补 1 次确实够。
#: 但 2026-11-29 遇到节 1319：视频 62 分钟、要求 52、平台只记 10 —— 差 42 分钟，
#: 补 1 次远远不够。用户拍板放宽到 3。
#: **但不会白播**：每次补播后比对「补播前后 done_minutes」，**涨 0 立刻停**
#: （见 `replay_gain` 逻辑），只有真在涨才继续补。
MAX_REPLAYS_PER_SECTION = 3

# **`ended` 状态的累计总时长上限**（2026-11-04 加的防死循环闸）。
#
# 1305 实测：视频 3011 秒（50.2 分）播完，平台只记 39/48 → 走「等 240s → 补播 → 再等」
# 流程，但 `ended_at` 被反复归零 → 等待期永远重来 → 日志每 70 秒刷一遍 `progress`+`ended`，
# **永不退出**（用户以为「又停了」，其实是原地打转）。
#
# ## 这个上限怎么算（2026-11-29 改）
#
# 原值 660 = 240（等待期）+ 300（一个补播窗口）+ 余量，对应「只补 1 次」。
# 现在补播上限放到 3 次、窗口放到 600 秒，**必须一起重算**，否则
#   `test_constant_exists_and_reasonable` 会失败 —— 它是故意这么设计的：
#   总闸 ≤ 等待期+窗口 时，第 2/3 次补播永远等不到，等于白改。
#
# 新值 = 1 次等待期 + 3 个补播窗口 + 余量
#      = 240 + 3×600 + 120 = 2160 秒（36 分钟）
#
# **为什么这样做不会退回死循环**（1305 那次是 2026-11-04 的教训）：
#   ① 补播次数有硬上限（`MAX_REPLAYS_PER_SECTION=3`），最多 3 次；
#   ② 2026-11-29 新增「补播后学时涨 0 立刻停」（`replay_no_gain`），
#      真无效时根本走不到第 2 次 —— 这个总闸只是**最后一道保险**。
# 所以即使放宽到 36 分钟，最坏情况受 ② 保护，不会像 1305 那样原地打转。
ENDED_SETTLE_SECONDS = 240        # `ended` 后兜底等待期：fresh 回读仍差时再等一会儿（1.8 实测通常是 0s）
#: `loading` 状态持续多久就主动重载播放页（2026-11-30 加）。
#:
#: ## 为什么需要（2026-11-29 23:56 实拍，白等 5 分钟）
#:
#: 日志时间线：
#:   23:56:32  rebuild                    ← 媒体重建
#:   23:56:32  tick 视频 0s · 页面计时 0 秒 ← 重建后归零
#:   23:57:02  loading  ← 之后**连续 9 次 loading**，位置卡在 2592 不动
#:   00:01:10  unknown                    ← 播放帧彻底消失
#:
#: `plan_action("loading")` 原来返回 `wait`（干等，本意是「还没加载完，别急」）。
#: 但**加载失败时它也一直等** —— 白等 5 分钟，最后播放帧没了。
#:
#: 现在：`loading` 连续超过这个秒数就主动重载（与 `rebuild`/`stalled`
#: 共用同一套「重载 + 冷却 + 次数上限」，不会变成重载风暴）。
#:
#: 为什么定 90 秒：正常从 loading 到有画面实测 10~30 秒；
#: 给 3 倍余量足够容错，又不至于等太久。
LOADING_TIMEOUT_SECONDS = 90

#: 补播窗口（秒）——**保持 300 不变**（2026-11-29 方案 A 拍板）。
#:
#: 我一度想放到 600（以为"差得多就要盯久点"），但和总闸约束冲突：
#:   `test_constant_exists_and_reasonable` 同时要求
#:     ① 总闸 > 等待期 + 一个窗口   （否则补播还没跑完就被砍）
#:     ② 总闸 < 1800               （单节不该被无限拖住）
#:   窗口 600 + 次数 3 → 总闸要 2160，**破了 ②**。
#:
#: 改用方案 A：**靠次数补，不靠拉长窗口**。一节课播完后再看 5 分钟，
#: 足够判断「学时到底有没有在涨」；3 次 × 5 分钟 = 15 分钟观察期。
REPLAY_WINDOW_SECONDS = 300

#: `ended` 累计总时长上限 —— **必须 > 等待期 + 一个补播窗口**，
#: 否则第 2/3 次补播永远等不到（`test_constant_exists_and_reasonable` 锁这个）。
#: 按公式：240 + 3×300 + 120 余量 = 1260 秒（21 分钟），**在半小时内** ✅
ENDED_TOTAL_MAX_SECONDS = float(
    ENDED_SETTLE_SECONDS + MAX_REPLAYS_PER_SECTION * REPLAY_WINDOW_SECONDS + 120
)

# 浏览器侧采样脚本：只读 DOM，不做任何操作
_PROBE_JS = """() => {
  const v = document.querySelector('video');
  const t = (v && isFinite(v.currentTime)) ? v.currentTime : null;
  const d = (v && isFinite(v.duration)) ? v.duration : null;
  return {
    t: t === null ? null : Math.round(t),
    d: d === null ? null : Math.round(d),
    paused: v ? v.paused : null,
    ended: v ? v.ended : null,
    hidden: document.hidden,
    updates: document.querySelectorAll('script[src*="updateTime.ashx"]').length,
    clock: (typeof m_time !== 'undefined') ? m_time : null,
  };
}"""


# ---------------------------------------------------------------- 纯判定（可单测）


def classify(sample: dict[str, Any] | None, prev: dict[str, Any] | None = None,
             elapsed: float | None = None) -> str:
    """给一次播放器采样定性 → `rebuild|hidden|ended|paused|stalled|unknown|ok`。

    顺序有讲究：**重建优先**——重建时的采样常常同时是 `paused=True`、`d=None`，
    若先判 paused 就会去 play，而真正该做的是重载（Q13）。
    """
    if not sample or (sample.get("t") is None and sample.get("d") is None):
        return "unknown"

    d = sample.get("d")
    if d is None or (isinstance(d, float) and math.isnan(d)):
        # 从来没有过有效时长 = 还没就绪（则不能把它当重建，否则会无休止重载）；
        # 先有时长后又没了 = 真的被重建了。
        return "rebuild" if (prev and prev.get("d") is not None) else "loading"

    t = sample.get("t")
    if prev and prev.get("t") is not None and t is not None:
        if t < prev["t"] - REBUILD_BACKSTEP_SECONDS:
            return "rebuild"

    if sample.get("hidden"):
        return "hidden"
    if sample.get("ended"):
        return "ended"
    if sample.get("paused"):
        return "paused"

    if prev and prev.get("t") is not None and t is not None and elapsed is not None:
        if elapsed >= STALL_MIN_ELAPSED:
            advanced = t - prev["t"]
            if advanced < 0:
                return "ok"            # 小幅回退（> -5 秒）不当重建，也不当卡顿，算抖动
            if elapsed - advanced > STALL_LAG_SECONDS:
                return "stalled"
    return "ok"


def plan_action(state: str, *, reloads: int = 0,
                seconds_since_reload: float | None = None,
                loading_seconds: float | None = None) -> str:
    """状态 → 动作：`none|play|foreground|reload|wait|escalate`。

    `ended` 给 `escalate`：站点在 `ended` 只 `stopLoop()` 停表、**不会跳下一节**，
    也不该由驱动层擅自重播（会多起一条计时链）。

    `loading_seconds`：当前已经连续 loading 多久（2026-11-30 加）。
    超过 `LOADING_TIMEOUT_SECONDS` 就重载 —— **加载失败时干等会白浪费**，
    见该常量的 docstring（2026-11-29 半夜白等 5 分钟后播放帧消失）。
    """
    if state == "ok":
        return "none"
    if state == "loading":
        # 还在正常加载范围内：等。
        if loading_seconds is None or loading_seconds < LOADING_TIMEOUT_SECONDS:
            return "wait"
        # 加载超时 —— 与 rebuild/stalled 同一套恢复策略（重载 + 冷却 + 上限）
        if reloads >= MAX_RECOVERIES_PER_SECTION:
            return "escalate"
        if seconds_since_reload is not None and seconds_since_reload < RELOAD_COOLDOWN_SECONDS:
            return "wait"
        return "reload"
    if state == "paused":
        return "play"
    if state == "hidden":
        return "foreground"
    if state == "stalled":
        # ⚠ 2026-11-04 实测改判：原来给 `wait`（干等），但 1305 因此**白丢 9 分钟学时**。
        #
        # 实测时间线（1305 3.2，视频 3011 秒 = 50.2 分）：
        #   01:30:36  平台 36/48   ← 正常，1:1
        #   01:33:57  stalled      ← 视频卡住
        #   01:36:06  平台 39/48   ← 之后**再也不涨**
        #   01:45:43  ended        ← 又过 12 分钟才播完
        # 结果视频播了 50.2 分，平台只记 39 分，差 9 分钟**永远补不回来**
        # （视频已播完、列表差 9 分 → `escalate` → 整节作废，60 分钟白跑）。
        #
        # 干等为什么没用：卡住时**画面不推进**，而平台按墙钟计时 →
        # 那段时间服务端不认账（与 Q13「媒体重建后服务端停止记账」同源）。
        # 恢复手段仍是 Q13 的结论：**重载播放页开新会话**，而不是继续挂着。
        # 与 `rebuild` 共用同一套「重载 + 冷却 + 次数上限」逻辑，避免重载风暴。
        if reloads >= MAX_RECOVERIES_PER_SECTION:
            return "escalate"
        if seconds_since_reload is not None and seconds_since_reload < RELOAD_COOLDOWN_SECONDS:
            return "wait"
        return "reload"
    if state == "ended":
        return "escalate"
    if state == "rebuild":
        if reloads >= MAX_RECOVERIES_PER_SECTION:
            return "escalate"
        if seconds_since_reload is not None and seconds_since_reload < RELOAD_COOLDOWN_SECONDS:
            return "wait"
        return "reload"
    return "wait"                      # unknown：不猜，等下一次采样


def should_replay(row: dict[str, Any] | None, replays: int,
                  max_replays: int = MAX_REPLAYS_PER_SECTION) -> bool:
    """视频播完、**fresh 回读且等过等待期**后学时仍差 → 是否值得重播补足（Q26）。

    2026-10-29 1.7 实测：ended 时列表 19/20（用的是 1 分钟前的回读快照），旧代码直接判“学时不涨”
    并停了整批；事后回读已是 20/20 `done`。1.8 复验把因果钉死：ended 瞬间 **fresh 回读**就到 20/20
    （`settled=0`）⇒ 1.7 那次是**快照过期**，不是丢分钟。

    等过 `ENDED_SETTLE_SECONDS` 仍差才是真差：重播补上（重播是增量记账，Q12：1.1 实测 46→54，不清零）。
    缺数据（None）一律不补：判不了就不动，交给人工看。
    """
    if replays >= max_replays:
        return False
    done_n = (row or {}).get("done_minutes")
    need_n = (row or {}).get("required_minutes")
    if not isinstance(done_n, int) or not isinstance(need_n, int):
        return False
    return done_n < need_n


def quota_gap(row: dict[str, Any]) -> int | None:
    """还差多少分钟达标；缺数据返回 None（**不把缺数据当达标**）。"""
    done, required = row.get("done_minutes"), row.get("required_minutes")
    if done is None or required is None:
        return None
    return max(0, required - done)


def _no_report_evidence(last_row: dict | None, prev_row: dict | None) -> dict:
    """判断"到底有没有在入账"，给 `no_report` 事件带上**证据**而不是结论。

    ⚠ 2026-11-28：原来 `no_report` 的日志文案写死「学时没在入账」——
    但实测那只是**上报计数没变**，学时其实在涨（`progress` 0→4→10→14）。
    把"上报慢"和"真的没入账"混为一谈，用户会以为白跑了。

    这里只提供事实：
      - `done_changed`：相对上一次回读，`done_minutes` 有没有增加；
      - `done_minutes` / `required_minutes`：当前值。
    判定留给看日志的人（以及 README 里的说明），日志不再替用户下结论。
    """
    cur = last_row or {}
    old = prev_row or {}
    cur_done = cur.get("done_minutes")
    old_done = old.get("done_minutes")
    changed = None
    if isinstance(cur_done, int) and isinstance(old_done, int):
        changed = cur_done > old_done
    return {"done_minutes": cur_done,
            "required_minutes": cur.get("required_minutes"),
            "done_changed": changed}


def section_status(row: dict[str, Any]) -> str:
    """一节的综合状态 → `done|pending|in_progress|not_started|unknown`。

    `pending` = 学时已够但服务端还没置「已完成」（有滞时，实测出现过 42/42 仍「学习中」）。
    """
    state = row.get("state") or "unknown"
    if state == "done":
        return "done"
    gap = quota_gap(row)
    if gap == 0:
        return "pending"
    if state == "learning":
        return "in_progress"
    if state == "not_started":
        return "not_started"
    return "unknown"


def at_login_page(url: str) -> bool:
    """当前 URL 是不是登录页 ⇒ **会话已失效的硬证据**（Q20）。

    2026-10-29 12:49 实测：守播中途整页被踢到 `Loginb.aspx`，播放帧与列表帧一起消失，
    所有采样变 null，`classify` 只能给 `unknown`，于是守播**静默转圈到总超时**。
    按路径精确比对（不用子串：`HidLogin.aspx` 包含 `login.aspx`，会误伤）。
    """
    path = urlparse(url or "").path.lower()
    return bool(path) and path in _LOGIN_PATHS


def shorten_url(url: str, limit: int = 80) -> str:
    """日志用短 URL：去掉 `rnd` 参数，避免每次回读都是一串随机数。"""
    clean = re.sub(r"([?&])rnd=[^&]*", "", url or "").replace("?&", "?")
    return clean[:limit]


def enough_with_margin(row: dict[str, Any],
                       margin_minutes: int = OVERRUN_MARGIN_MINUTES) -> bool:
    """达标线：`已完成学时 ≥ 学时要求 + 余量`（C11：**不停在“刚刚好”**）。

    为什么要余量：最后一分钟的 `updateTime` 碰上 503/断网就不会入账（R1 只对单次抖动自愈），
    停在刚好等于要求时，服务端少记一分钟就卡在 `要求-1`，表现为“视频播完了却还是学习中”。
    `margin_minutes=0` 时退化为“达到要求即可”。
    """
    done_n = (row or {}).get("done_minutes")
    need_n = (row or {}).get("required_minutes")
    if not isinstance(done_n, int) or not isinstance(need_n, int):
        return False
    return done_n >= need_n + margin_minutes


def report_summary(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """上报状态码汇总（Q20 取证用）。

    会话失效时最容易分辨的就是这里：上报返回 **200** = 服务端照收（问题在页面侧）；
    返回 **302** = 被重定向到登录页（会话已死）；**500** = 服务端报错。
    只统计状态码，不碰 URL 参数与响应体。
    """
    counts: dict[str, int] = {}
    for r in reports or []:
        key = str(r.get("status"))
        counts[key] = counts.get(key, 0) + 1
    tail = [r.get("status") for r in (reports or [])[-5:]]
    return {"count": len(reports or []), "by_status": counts, "last": tail}


def meets_required(row: dict[str, Any]) -> bool:
    """列表学时是否已达「学时要求」（**不含余量**）。

    单独拎出来是因为 **视频播完（`ended`）时要求与余量可能无法同时满足**：
    2026-10-29 1.3 实测——视频时长 47 分 53 秒，播完时列表 46（要求 45，余量线 47）。
    此时已达标且去无可去（没法再超跑），必须按达标收工，而不是转人工。
    """
    done_n = (row or {}).get("done_minutes")
    need_n = (row or {}).get("required_minutes")
    if not isinstance(done_n, int) or not isinstance(need_n, int):
        return False
    return done_n >= need_n


def pick_next_section(rows: list[dict[str, Any]], current_id: str | None = None) -> dict[str, Any] | None:
    """按页面顺序挑下一个要学的节：跳过已完成的，从当前节之后开始找。"""
    ordered = sorted(rows, key=lambda r: r.get("idx", 0))
    if current_id is not None:
        idx_of_current = next(
            (i for i, r in enumerate(ordered) if str(r.get("platform_chapter_id")) == str(current_id)),
            None,
        )
        if idx_of_current is not None:
            ordered = ordered[idx_of_current + 1:]
    for row in ordered:
        if row.get("platform_chapter_id") is None:
            continue                   # 取不到 ID 的行不能点开，跳过而不是用名称猜
        if section_status(row) != "done":
            return row
    return None


# ---------------------------------------------------------------- Playwright 薄壳


class GxksDriver:
    """把“页面操作”收在一个类里，方便换成假对象做集成测试。

    约定：**本类只做 IO，不做判定**；判定一律调用上面的纯函数。
    """

    def __init__(self, page: Any, *, settle_seconds: float = 3.0, page_timeout_ms: int = 60000) -> None:
        self.page = page
        self.settle_seconds = settle_seconds
        self.page_timeout_ms = page_timeout_ms
        self._reloads = 0
        self._last_reload: float | None = None
        #: 最近一次采样到的视频总长（秒）。`clear_resume_cookie_if_at_end`
        #: 在「播放帧还没打开」时用它判断续播点是否已在结尾。
        self._last_duration: int | None = None

    # ---------------------------------------------------------- 帧定位

    def frames(self) -> list[Any]:
        return list(self.page.frames)

    def list_frame(self) -> Any | None:
        return next((f for f in self.frames() if selectors.LIST_PATH in (f.url or "")), None)

    def player_frame(self) -> Any | None:
        """播放页帧只能按 URL 找：`showframe()` 会把 iframe 名字改写（实测变 `t`）。"""
        return next((f for f in self.frames() if selectors.STUDY_FRAME_URL_HINT in (f.url or "")), None)

    # ---------------------------------------------------------- 列表读取

    @staticmethod
    def cache_busted(url: str) -> str:
        """给列表 URL 换个时间戳 `rnd`：实测固定 `rnd=100` 会读到旧快照。"""
        stamp = str(int(time.time() * 1000))
        if re.search(r"([?&]rnd=)\d+", url):
            return re.sub(r"([?&]rnd=)\d+", lambda m: m.group(1) + stamp, url)
        return url + ("&" if "?" in url else "?") + f"rnd={stamp}"

    def _parse_settled(self, *, min_rows: int = 1, tries: int = 10) -> dict[str, Any]:
        """等行数稳定再解析当前 DOM（不自己导航）。

        ⚠ 实测读早了只出 6 行且分页为 None（Q9），静默少读几节比报错更危险。
        """
        last: list[dict[str, Any]] = []
        budget = int(self.settle_seconds * 1000 * 3 / max(1, tries))
        for _ in range(tries):
            self.page.wait_for_timeout(budget)
            frame = self.list_frame()
            if frame is None:
                continue
            parsed = listparse.parse_course_page(frame.content())
            rows = parsed["rows"]
            if len(rows) >= min_rows and len(rows) == len(last):
                return parsed
            last = rows
        frame = self.list_frame()
        return listparse.parse_course_page(frame.content()) if frame else {"rows": last, "pager": {}}

    def ensure_list_context(self) -> bool:
        """确保列表页处在**外层框架的 iframe 里**（2026-11-03 实测修）。

        ## 为什么必须这样

        直接 GET `LibraryStudyList.aspx`（裸页）能读到行，但**分页控件不渲染**：
        实测裸页只有 6~7 行、`PageSplit1_BtnNext` 不存在、页码标签解析为 None；
        而从 `MainPage.aspx?menu=3&subMenu=4` 的 `iframe[name=main]` 进去，
        同一份数据是 **9 行 + 分页 1/4（有下一页）**。

        原因：站点的分页控件由外层框架/脚本渲染，裸页没有外层 → 没有分页。

        ## 后果（这个坑踩了两次）

        ① 2026-10-29 记录的 4 页 = 在 iframe 里读到的；`read_page()` 的 GET
           cache-bust 会把 iframe 导航到裸页 → 之后 `next_page()` 找不到按钮 →
           「第 2 页之后翻不动，停在 2/4」，只读到第 1 页的 9 节。
        ② 2026-11-03 用户发现「刷新完还是 9 节、面板数据不动」——同一个根因。

        所以：**读列表前先回到 iframe 上下文**，翻页全程不脱离外层框架。
        """
        frame = self.list_frame()
        if frame is not None:
            # 已经在 iframe 里：还要确认它不是「裸页」——
            # 裸页的 URL 与 iframe 的 URL 一样，靠分页控件是否存在来区分。
            try:
                pager = listparse.parse_pager(frame.content())
                if pager.get("total") is not None or pager.get("has_next") is not None:
                    return True                 # 有分页控件 → 上下文正确
            except Exception:                                  # noqa: BLE001
                pass
        # 不在 iframe 里（或分页控件缺失）→ 从学习入口重新进
        try:
            self.page.goto(selectors.MAIN_PAGE, wait_until="domcontentloaded",
                           timeout=self.page_timeout_ms)
            self.page.wait_for_timeout(self.settle_seconds * 1000)
        except Exception:                                      # noqa: BLE001
            return False
        frame = self.list_frame()
        if frame is None:
            return False
        # 等列表帧真的出分页控件（外层框架是异步塞 iframe 的）
        for _ in range(10):
            try:
                pager = listparse.parse_pager(frame.content())
                if pager.get("total") is not None or pager.get("has_next") is not None:
                    return True
            except Exception:                                  # noqa: BLE001
                pass
            self.page.wait_for_timeout(self.settle_seconds * 1000)
        return False

    def read_page(self, *, min_rows: int = 1, tries: int = 10) -> dict[str, Any]:
        """读**当前页** → `{rows, pager}`。

        ⚠ **不在 iframe 里就重载外层学习入口页**（`ensure_list_context`），
        而不是直接 GET 裸的 `LibraryStudyList.aspx` —— 裸页**没有分页控件**，
        读了也只能拿到第 1 页（见 `ensure_list_context` 的 docstring）。
        """
        if not self.ensure_list_context():
            frame = self.list_frame()
            return {"rows": [], "pager": {}}
        frame = self.list_frame()
        if frame is None:
            return {"rows": [], "pager": {}}
        # ⚠ **不要 GET 裸页**（`frame.goto(cache_busted(url))`）—— 那样 iframe 会变成
        # 裸页，分页控件随之消失，后面 `next_page()` 必然点不动（2026-11-03 实测）。
        # 改成**在 iframe 内触发一次 ASP.NET 回发**（点搜索按钮）：既刷新了数据，
        # 又保持在外层框架里，分页控件还在。
        try:
            btn = frame.query_selector("#btnSearch") or frame.query_selector(
                "input[type=submit]")
            if btn is not None:
                btn.click(timeout=self.page_timeout_ms)
                self.page.wait_for_timeout(self.settle_seconds * 1000)
        except Exception:                                  # noqa: BLE001  网络抖动不该直接失败
            pass
        return self._parse_settled(min_rows=min_rows, tries=tries)

    def prev_page(self) -> bool:
        """点「上一页」（同样是 ASP.NET 回发）。"""
        frame = self.list_frame()
        if frame is None:
            return False
        try:
            btn = frame.query_selector(selectors.PAGER_PREV)
            if btn is None:
                return False
            btn.click(timeout=self.page_timeout_ms)
        except Exception:                                  # noqa: BLE001
            return False
        self.page.wait_for_timeout(self.settle_seconds * 1000)
        return True

    def refresh_here(self, *, min_rows: int = 1, tries: int = 10) -> dict[str, Any]:
        """刷新**当前页**并解析（第 2 页及之后靠回发绕缓存，GET 会跳回第 1 页）。

        第 1 页直接用 GET cache-bust（便宜且不变页号）；其余页用「下一页→上一页」
        或「上一页→下一页」来回一次取得新响应（Q8 已用同法绕过服务端缓存）。

        ⚠ **翻页不影响播放**（2026-11-04 实测）：列表页与播放页是**两个不同的 frame**
        （`LibraryStudyList.aspx` vs `LibraryStudy.aspx`），翻页只动列表 frame。
        实测 `next_page()`+`prev_page()` 期间视频 `currentTime` 连续在涨。

        ⚠ **但不要在诊断时随手调它**（2026-11-04 踩到，见 devlog `-03` 错误 1）：
        诊断「播放被 rebuild 打断」时，我反复调 `read_row` / `next_page`，
        **每一次都精确对应日志里的一次 `rebuild`** —— 探针自己制造了要查的现象。
        **诊断运行中的东西，绝不能同时操作它。**
        """
        pager = self.current_pager()
        cur = pager.get("current")
        if not isinstance(cur, int) or cur <= 1:
            return self.read_page(min_rows=min_rows, tries=tries)
        if pager.get("has_next"):
            self.next_page()
            self.prev_page()
        elif pager.get("has_prev"):
            self.prev_page()
            self.next_page()
        return self._parse_settled(min_rows=min_rows, tries=tries)

    def read_row(self, section_id: str | int) -> dict[str, Any] | None:
        """回读某一节的列表行——**这是唯一的达标判据来源**。

        ## ⚠ 必须逐页找（2026-11-07 修的真 bug，代价是白丢一整节）

        原来只读**当前页**：

        ```python
        for row in self.refresh_here()["rows"]:   # ← 只有当前页
        ```

        而一节可能在**任何一页**（实测 1317 在**第 5 页**，课程共 6 页）。
        当前页一旦不在那一页，这里就永远返回 `None` → 上层报
        `ended_short 列表 None/None` → 判「学时不涨」→ **整节作废**。
        实测那天：视频真播了 24 分钟，平台**已记 19/19 已完成**，却被本地判失败。

        现在改成 `find_section([id])`（逐页找、找到后停在那一页）。
        `find_section` 会先 `goto_page(1)` 再逐页扫 —— 比"刷新当前页"多花几次回发，
        但**正确率是 100%**；而回发本身很便宜（`_click_pager` 用 `__doPostBack`，
        不再有 60 秒点击超时）。

        ⚠ **代价**：每次回读会把列表翻到目标节所在页。这不影响播放
        （列表页与播放页是两个独立 frame，见 `refresh_here` 的说明）。
        """
        row = self.find_section([str(section_id)])
        if row is not None:
            return row
        # 兜底：逐页没找到（可能是缓存页数变化 / 翻页失败）→ 至少试一次当前页
        for row in self.refresh_here()["rows"]:
            if str(row.get("platform_chapter_id")) == str(section_id):
                return row
        return None

    # ---------------------------------------------------------- 课程（多课程）

    def list_courses(self) -> list[dict[str, Any]]:
        """读课程下拉：`[{value, text, selected}]`（一页就能拿全，不用翻页）。

        【实测 2026-10-29】当前账号只有 1 项（`32 / 军事理论`）。列表页一旦有第二门课，
        这里会自动多出一项——**调用方不必知道具体课程**。
        """
        frame = self.list_frame()
        if frame is None:
            return []
        try:
            return frame.evaluate(
                """(sel) => {
                  const s = document.querySelector(sel);
                  if (!s) return [];
                  return Array.from(s.options).map(o => ({
                    value: o.value, text: (o.text || '').trim(), selected: o.selected }));
                }""", f"#{selectors.COURSE_SELECT_ID}")
        except Exception:                                  # noqa: BLE001
            return []

    def current_course(self) -> str:
        """读**当前选中**的课程 value（没有课程维度的账号返回 ""）。

        为什么要它（2026-11-03 用户发现）：节列表缓存按课程分文件存
        （`sections_<代号>_<课程value>.json`），刷课脚本回写时必须知道自己在
        哪门课下 —— 否则回写进 `sections_<代号>.json`（老文件），
        面板读的是 `sections_<代号>_32.json`，两边永远对不上。
        """
        for c in self.list_courses():
            if c.get("selected"):
                return str(c.get("value") or "")
        return ""

    def select_course(self, value: str | int) -> bool:
        """切到指定课程并**回读校验**；校验不过返回 False。

        ⚠ 切换方式**未证实**：当前账号 `ddlClass` 只有一门课、`onchange` 为空，无法确认站点
        用哪种方式切换（`__doPostBack('ddlClass','')`？换 URL？）。所以这里只做“最低假设”：
        选中 + 派发 change + 若页面有 `__doPostBack` 就回发一次，然后回读 `selected` 校验。
        失败由调用方报“该课程切不过去”，**不重试、不猜**（“不能硬闯”的同一原则）。
        """
        frame = self.list_frame()
        if frame is None:
            return False
        try:
            ok = frame.evaluate(
                """([sel, val]) => {
                  const s = document.querySelector(sel);
                  if (!s) return false;
                  const id = sel.replace(/^#/, '');
                  const hit = Array.from(s.options).some(o => o.value === String(val));
                  if (!hit) return false;
                  s.value = String(val);
                  s.dispatchEvent(new Event('change', { bubbles: true }));
                  try { if (typeof __doPostBack === 'function') __doPostBack(id, ''); } catch (e) {}
                  return true;
                }""", [f"#{selectors.COURSE_SELECT_ID}", str(value)])
        except Exception:                                  # noqa: BLE001
            return False
        if not ok:
            return False
        self.page.wait_for_timeout(self.settle_seconds * 1000)
        for c in self.list_courses():
            if str(c.get("value")) == str(value):
                return bool(c.get("selected"))
        return False

    # ---------------------------------------------------------- 翻页

    def current_pager(self) -> dict[str, Any]:
        """从当前 DOM 读分页状态（**不重载页面**）：`{current, total, has_next, has_prev}`。"""
        frame = self.list_frame()
        if frame is None:
            return {}
        try:
            return listparse.parse_pager(frame.content())
        except Exception:                                  # noqa: BLE001
            return {}

    def _click_pager(self, button_id: str) -> bool:
        """点分页按钮（`下一页` / `上一页`），**用 `__doPostBack` 而不是 `elem.click()`**。

        ## 为什么必须这样（2026-11-07 抓到的 P0，代价是白等 24 分钟）

        分页按钮是 `<a href="javascript:__doPostBack('PageSplit1$BtnPrevious','')">`。
        用 Playwright 的 `elem.click()` 会：

        ```
        ElementHandle.click: Timeout 60000ms exceeded
        ```

        —— 因为点击触发**整页回发**，Playwright 等"这次 action 完成"时页面已经走了，
        于是**卡满 60 秒超时**并返回 False。实测换成在页内直接 `eval` 那个
        `javascript:` 表达式，**立刻翻页成功**（6→5 页）。

        后果有多严重（实测事故）：`read_row()` 只读**当前页**，而 1317 在第 5 页。
        每次回读都卡 60 秒 + 停在错页 → `read_row` 永远返回 `None` →
        `ended_short 列表 None/None` → 判「学时不涨」→ **整节作废**。
        而平台那边其实**已记上 19/19 分钟、状态已完成**（只读核实过）。

        ## 为什么还要兼容 click

        按钮可能不只是 `__doPostBack`（站点改版后的兜底）：`href` 里没有
        `__doPostBack` 时才退回 `click()`。两条路都失败才返回 False。
        """
        frame = self.list_frame()
        if frame is None:
            return False
        try:
            got = frame.evaluate(
                """(id) => {
                  const a = document.getElementById(id);
                  if (!a) return 'no-btn';
                  const h = a.getAttribute('href') || '';
                  if (h.indexOf('__doPostBack') >= 0) {
                    // eslint-disable-next-line no-eval
                    eval(h.replace('javascript:', ''));
                    return 'postback';
                  }
                  a.click();
                  return 'click';
                }""", button_id)
            if got == "no-btn":
                return False
        except Exception:                                  # noqa: BLE001
            return False
        self.page.wait_for_timeout(self.settle_seconds * 1000)
        return True

    def next_page(self) -> bool:
        """翻到「下一页」。分页是 ASP.NET 回发（`__doPostBack`），**不能用 URL 参数翻页**。"""
        return self._click_pager(selectors.PAGER_NEXT.lstrip("#"))

    def prev_page(self) -> bool:
        """点「上一页」。

        为什么需要它（2026-11-04 实测的真 bug）：
        `goto_page()` 原来**只会往后翻**，没有往前的能力。刷完一节需要重新挑节时，
        列表可能停在第 4 页而目标在第 1 页 → `goto_page(1)` 永远失败 →
        `find_section()` 里 `if not goto_page(1): return None` 直接判「没有未完成的节」
        **错误收工**（实测：第 4 页明明还有 9 节「未学习」，却报「列表里没有未完成的节了」）。
        """
        frame = self.list_frame()
        if frame is None:
            return False
        try:
            btn = frame.query_selector(selectors.PAGER_PREV)
            if btn is None:
                return False
            if not btn.is_enabled():
                return False
        except Exception:                                  # noqa: BLE001
            return False
        return self._click_pager(selectors.PAGER_PREV.lstrip("#"))

    def goto_page(self, target: int, *, max_steps: int = 12) -> bool:
        """翻到第 `target` 页（1 基）。已在目标页直接返回 True；失败返回 False。

        ⚠ **双向**翻页（2026-11-04 修）：原来只会 `next_page()`，
        当前页在目标页**之后**时永远回不去 → 见 `prev_page()` 的说明。
        """
        target = max(1, int(target))
        for _ in range(max_steps):
            pager = self.current_pager()
            cur = pager.get("current")
            if not isinstance(cur, int):
                return False
            if cur == target:
                return True
            if cur < target:
                if not pager.get("has_next"):
                    return False
                moved = self.next_page()
            else:
                moved = self.prev_page()
            if not moved:
                return False
            if self.current_pager().get("current") == cur:   # 点了没动：不硬转
                return False
        return False

    def find_section(self, section_ids: list[str] | None = None,
                     *, max_pages: int = 12) -> dict[str, Any] | None:
        """逐页找目标节，**找到后停在该页**（后续 `read_row` 靠当前页）。

        `section_ids` 为空 → 找第一个未完成（`state != done`）的节；给了就找 id 命中的。
        2026-10-29 实测：列表 `1/4` 共 **36 节**，而调度器原只在当前页挑节 ⇒ 第 1 页 9 节
        跑完后会误报“没有未完成的节”而收工。
        """
        if not self.goto_page(1):
            return None
        page_no = 1
        while page_no <= max_pages:
            # 第 1 页用 GET（顺带拿新数据）；翻过的页只能解析当前 DOM，再 GET 就回第 1 页了
            parsed = self.read_page() if page_no == 1 else self._parse_settled()
            for row in parsed["rows"]:
                if section_ids:
                    if str(row.get("platform_chapter_id")) in section_ids:
                        return row
                elif section_status(row) != "done":
                    return row
            if not (parsed.get("pager") or {}).get("has_next"):
                return None
            if not self.next_page():
                return None
            page_no += 1
        return None

    # ---------------------------------------------------------- 进入节

    def open_section(self, section_id: str | int) -> bool:
        """在列表里点「开始学习」（等价于 `showframe('名', ID)`），并等播放帧就绪。

        ## ⚠ 开节前先处理「续播点在结尾」（2026-11-29 用户实拍，方案 A）

        用户：「播放器开始就是暂停的，没有实际在播放」。探针实测：

            t=3715 d=3715  paused=true  ended=true  m_time=1  readyState=4

        视频**一打开就在结尾** → 立刻 ended → 画面不动、学时不动。

        根因：上次播到 3715（结尾）但学时只记 32/52，续播 cookie 记着 3715，
        进页时 `myload()` seek 回去。

        **只在「已到结尾」时清**（`clear_resume_cookie_if_at_end`）：
        正常续播（学到一半、断了）仍然有效，不会每节都从头重播。
        """
        self.clear_resume_cookie_if_at_end(section_id)
        frame = self.list_frame()
        if frame is None:
            return False
        clicked = frame.evaluate(
            """(id) => {
              for (const a of document.querySelectorAll('a[onclick^="showframe"]')) {
                const oc = a.getAttribute('onclick') || '';
                if (oc.replace(/\\s/g, '').includes(',' + id + ')')) { a.click(); return true; }
              }
              return false;
            }""",
            str(section_id),
        )
        if not clicked:
            return False
        for _ in range(20):
            self.page.wait_for_timeout(1000)
            if self.sample_player().get("d") is not None:
                return True
        return self.player_frame() is not None

    # ---------------------------------------------------------- 播放器

    def sample_player(self) -> dict[str, Any]:
        frame = self.player_frame()
        if frame is None:
            return {}
        try:
            sample = frame.evaluate(_PROBE_JS)
            # 记住最近一次的视频总长（2026-11-29）：`clear_resume_cookie_if_at_end`
            # 要判断「续播点是不是已经到结尾」，但那时播放帧还没打开、读不到 duration。
            # 用上一次采样到的值兜底（同一节重复学时段长不变，够用）。
            d = (sample or {}).get("d")
            if isinstance(d, int) and d > 0:
                self._last_duration = d
            return sample
        except Exception:                                  # noqa: BLE001  帧正在重建时会抛
            return {}

    def play(self) -> bool:
        """开始/继续播放。

        ⚠ **绝不篡改 `currentTime`**（PLAN.md §8 硬性约定）：
        「由平台播放器自然播放、自然上报进度心跳；**绝不跳帧/篡改 currentTime**
        （学习通可检测跳秒）」。所以这里只调 `play()`，不 seek。
        """
        frame = self.player_frame()
        if frame is None:
            return False
        return bool(frame.evaluate(
            """() => {
              if (typeof player !== 'undefined' && player && player.play) { player.play(); return true; }
              const v = document.querySelector('video');
              if (v) { v.play(); return true; }
              return false;
            }"""
        ))

    def mute(self) -> bool:
        """静音。**每次重载都会生成新的 video 元素，静音必须重设**，所以巡检循环每轮都调。"""
        frame = self.player_frame()
        if frame is None:
            return False
        try:
            return bool(frame.evaluate(
                "() => { const v = document.querySelector('video');"
                " if (!v) { return false; } v.muted = true; return true; }"
            ))
        except Exception:                                  # noqa: BLE001  帧重载中会抛
            return False

    def pause(self) -> bool:
        """停表：**抵达达标后必须调**，否则学时继续累加（C9：学时按累计播放时长计）。"""
        frame = self.player_frame()
        if frame is None:
            return False
        try:
            return bool(frame.evaluate(
                "() => { let ok = false;"
                " if (typeof player !== 'undefined' && player && player.pause) { player.pause(); ok = true; }"
                " const v = document.querySelector('video'); if (v) { v.pause(); ok = true; }"
                " return ok; }"
            ))
        except Exception:                                  # noqa: BLE001
            return False

    def leave_player(self) -> bool:
        """离开播放页：唯一能**彻底**停表的手段。

        2026-10-29 12:32 实测：守播在达标后调了 `pause()`（`paused=True` 已确认），
        但约 4 分钟后**播放自行恢复**，`t` 从 2166 回到 0 重播、`d` 由 2614 变 2615
        （媒体元素被重建过），学时 43 → **48**。⇒ “调过 pause”不等于“停了”。
        只有把播放页导航走（`m_time` 所在文档被卸载）才能保证计时链不复活。
        """
        frame = self.player_frame()
        if frame is None:
            return False
        try:
            frame.goto("about:blank", wait_until="commit", timeout=20000)
            return True
        except Exception:                                  # noqa: BLE001
            return False

    def ensure_foreground(self) -> None:
        """`document.hidden` 时把窗口拉回前台：本站 hidden 会自动暂停 + 停表。"""
        try:
            self.page.bring_to_front()
        except Exception:                                  # noqa: BLE001
            pass

    def reload_player(self) -> bool:
        """重载播放页 = 开新会话。**这是重建后恢复记账的手段**（Q13）。"""
        frame = self.player_frame()
        if frame is None:
            return False
        url = frame.url
        try:
            frame.goto(url, wait_until="commit", timeout=self.page_timeout_ms)
        except Exception:                                  # noqa: BLE001
            return False
        self._reloads += 1
        self._last_reload = time.monotonic()
        self.page.wait_for_timeout(5000)
        return self.player_frame() is not None

    def resume_point(self, section_id: str | int) -> int | None:
        """读这一节的续播点（cookie 值 = 上次播放位置，单位秒）。

        没这条 cookie / 值不是数字 → None。
        只读，不改任何东西。
        """
        name = str(section_id or "").strip()
        if not name:
            return None
        try:
            for c in self.page.context.cookies():
                if c.get("name") == name:
                    v = str(c.get("value") or "").strip()
                    return int(float(v)) if v else None
        except Exception:                                  # noqa: BLE001
            pass
        return None

    def clear_resume_cookie_if_at_end(self, section_id: str | int) -> bool:
        """**续播点已经到视频结尾**时，清掉它 —— 否则重开这节会立刻 ended。

        ## 为什么需要（2026-11-29 19:41 用户实拍）

        「播放器开始就是暂停的，没有实际在播放」。探针实测：

            t=3715 d=3715  paused=true  ended=true
            m_time=1  playFlag=false  readyState=4

        视频**一打开就在结尾** → 立刻 ended → 画面不动、学时不动。

        根因还是续播 cookie：上次播到 3715（结尾），cookie 记着，
        进页时 `myload()` seek 回去 → 一开就 ended。

        ## 为什么不能「每次都清」

        正常续播是**有用的**：一节 62 分钟，昨天学了 30 分钟，今天应该从 30 分继续。
        无脑清 cookie 会让每节都从 0 重播 —— 白耗几十分钟。
        所以只在「**已经播完**」时清（`>= duration - END_TOLERANCE`）。

        `duration` 从当前播放帧读不到（还没打开），改用 `self._last_duration`
        （上一次采样记住的），读不到就退回一个保守阈值。
        """
        point = self.resume_point(section_id)
        if point is None:
            return False
        dur = getattr(self, "_last_duration", None)
        if dur is None:
            # 还没采样过（刚启动）：不知道总长，用保守判断——
            # 位置 > 1 小时基本只可能是「播到结尾」的长视频。
            at_end = point >= 3600
        else:
            at_end = point >= max(0, int(dur) - 10)     # 结尾 10 秒内算「已播完」
        if at_end:
            ok = self.clear_resume_cookie(section_id)
            if ok:
                print(f"      续播点在结尾（{point}s / 总长 {dur or '未知'}s）"
                      f"→ 已清 cookie，本节从头播")
            return ok
        return False

    def clear_resume_cookie(self, section_id: str | int) -> bool:
        """清掉**这一节**的续播点 cookie。补播前必须先调，否则会跳回结尾。

        ## 为什么需要（2026-11-29 查实的根因）

        `docs/gxks/gaoxiaokaoshi.md` §2.10 第 7/16 条实测：
        **续播点写在浏览器 cookie 里，键名就是节 ID，值 = 当前秒**，
        `setTimes()` 每秒刷新，有效期 10 天；进页时 `myload()` 首次 play 会读它并
        `player.seek()`（`_init==0` 只执行一次）。

        于是「补播」= `reload_player()` 重载页面 → 页面立刻 seek 回上次位置（结尾）
        → 一开就 `ended` → 学时永远补不上。

        历史证据（`gxks-study-test-20261128-210742.log`）：
            01:23:55  replay_short 第 1/1 次补播
            01:24:00  tick 视频 3714/3715s · 页面计时 0 秒   ← 位置在结尾、m_time 归零

        ## 为什么只删这一条

        用 `clear_cookies(name=...)` **精准删**，而不是「全量读出→过滤→写回」——
        后者中间若有并发写入会丢 cookie（**丢登录态 = 整轮白跑**）。
        Playwright 原生支持按 name 过滤，没必要冒险。

        删不到（cookie 不存在 / context 不支持）一律返回 False，**不抛异常**：
        补播是补救措施，清 cookie 失败也不该让整节崩掉。
        """
        name = str(section_id or "").strip()
        if not name:
            return False
        try:
            self.page.context.clear_cookies(name=name)
            return True
        except Exception:                                  # noqa: BLE001
            return False

    def replay_from_start(self, section_id: str | int) -> bool:
        """**从头**补播：先清续播 cookie，再重载播放页。

        与 `reload_player()` 的差别就一行：多清一次 cookie。
        不加这个的话补播**必然失败**（重载后被 seek 回结尾，5 秒内又 ended）。
        """
        self.clear_resume_cookie(section_id)
        return self.reload_player()

    def probe_player_detail(self) -> dict[str, Any]:
        """**只读**抓播放器细节，用于诊断「补播后位置没归零」。

        ## 为什么单独加这个方法（2026-11-29 用户要求「加日志诊断，你查看」）

        现象：`5.2 信息化作战平台` 视频 3715 秒（62 分钟），平台只记 10 分钟，
        要求 52 分钟。补播（`replay_short`）后位置仍在 `3714/3715`（结尾），
        一开就 `ended`，学时补不上。历史日志还有 `页面计时 0 秒`（`m_time` 归零）。

        要定位就得知道补播**前后**播放器到底什么状态。但`_PROBE_JS` 只取
        t/d/paused/ended/clock —— **分不清「页面没加载完」和「真的在结尾」**。
        所以这里补更细的字段：

          readyState   0=HAVE_NOTHING / 1=METADATA / 2=CURRENT / 3=FUTURE / 4=ENOUGH
          networkState 0=EMPTY / 1=IDLE / 2=LOADING / 3=NO_SOURCE
          seekableEnd  可跳转区间的末端（判断能不能 seek 到 0）
          err          MediaError.code（1=ABORTED 2=NETWORK 3=DECODE 4=SRC_NOT_SUPPORTED）

        ⚠ 纯读：只 `document.querySelector` + 读属性，**不 play、不 seek、不改 DOM**。
        这样它可以在「用户正在学习」的浏览器上安全运行（此前我因写操作卡死过两次）。
        """
        frame = self.player_frame()
        if frame is None:
            return {"frame": None}
        try:
            detail = frame.evaluate("""() => {
              const v = document.querySelector('video');
              const out = {
                n_video: document.querySelectorAll('video').length,
                frame_url: location.href.slice(0, 100),
                m_time: (typeof m_time !== 'undefined') ? m_time : null,
              };
              if (!v) { out.video = null; return out; }
              let seekEnd = null;
              try {
                if (v.seekable && v.seekable.length) {
                  seekEnd = Math.round(v.seekable.end(v.seekable.length - 1));
                }
              } catch (e) { seekEnd = 'err'; }
              out.video = {
                t: isFinite(v.currentTime) ? Math.round(v.currentTime) : null,
                d: isFinite(v.duration) ? Math.round(v.duration) : null,
                paused: v.paused,
                ended: v.ended,
                readyState: v.readyState,
                networkState: v.networkState,
                seekableEnd: seekEnd,
                err: v.error ? v.error.code : null,
                src_tail: String(v.currentSrc || v.src || '').slice(-40),
              };
              return out;
            }""")
            return detail if isinstance(detail, dict) else {"frame": "bad"}
        except Exception as exc:                           # noqa: BLE001
            return {"frame": "err", "error": f"{type(exc).__name__}: {str(exc)[:60]}"}

    # ---------------------------------------------------------- 守播

    def watch(self, section_id: str | int, *, interval: float = 30.0,
              max_seconds: float = 6 * 3600, read_progress_every: float = 600.0,
              margin_minutes: int = OVERRUN_MARGIN_MINUTES,
              max_replays: int = MAX_REPLAYS_PER_SECTION,
              on_event: Any = None) -> dict[str, Any]:
        """守一节：保活 + 重建恢复 + 定期回读达标。

        `margin_minutes`：**超跑余量**（2026-10-29 用户要求）。不要停在“刚刚好”：最后那一分钟的
        `updateTime` 碰上 503/断网就不会入账，列表会卡在 `要求-1`，变成“视频播完了却还显示学习中”。
        所以判定线是 `已完成学时 ≥ 要求 + 余量`，而不是 `≥ 要求`。

        `max_replays`：视频播完但学时**连要求都没到**时，重播补足（Q26）。重播是增量记账（Q12），
        不会清零已得学时；补播阶段只盯 `REPLAY_WINDOW_SECONDS`，一旦够要求立即收工。

        返回 `{result, seconds, reloads, rebuilds, last_row}`，
        `result` ∈ `done|pending|timeout|escalate`（由调用方决定要不要切下一节）。
        """
        started = time.monotonic()
        watch_until = started + max_seconds
        replays = 0
        ended_at: float | None = None
        # **已结束状态的累计时长**（2026-11-04 修：ended 死循环）
        #
        # 现象：1305 播完（视频 3011 秒=50.2 分）但平台只记 39/48，于是
        #   ended → 等 240s → 仍 39 → 补播 1 次 → 又 ended → 又把 ended_at 归零
        #   → 等待期永远重来 → 日志每 70 秒刷一次 `progress 39/48` + `ended`，
        #   **永不退出、也不切下一节**（用户看到「又停了」其实是它在原地打转）。
        #
        # 补播次数上限（`max_replays`）管不住它：`ended_at` 归零后等待期重新算，
        # `should_replay` 虽然返回 False，但代码走的是 `continue`（继续等），
        # 不是 `return`。所以要有**一个总闸**：ended 状态累计超过
        # `ENDED_TOTAL_MAX_SECONDS` 就认命退出（交给上层切下一节）。
        ended_total = 0.0
        ended_since: float | None = None
        prev: dict[str, Any] | None = None
        prev_at = started
        rebuilds = 0
        pause_recoveries = 0
        last_updates: int | None = None
        last_update_at = started
        # 已观察到的上报间隔（秒）。`no_report` 阈值按它自适应，
        # 因为平台上报节奏会变（11-08 实测 60~70s，11-28 实测 120s）。
        update_intervals: list[float] = []
        # 心跳用（2026-11-04）：页面自己的计时器 `m_time`（墙钟，每采样都有）
        last_clock: int | None = None
        last_tick_at = started
        next_read = started
        last_row: dict[str, Any] | None = None
        # 上一次回读的 row（只给 `no_report` 判「学时有没有涨」用）
        prev_row_for_evidence: dict[str, Any] | None = None
        # 补播前的学时（2026-11-29）：补播后第一次 fresh 回读与它比，
        # 涨 0 就判定补播无效、立刻停（用户要求「1 次没涨就要查原因」）。
        # ⚠ 必须在这里初始化：fresh 回读块在补播块**之前**也可能走到，
        #   不预置会 UnboundLocalError。
        replay_before: int | None = None
        # 连续 loading 的起点（2026-11-30）：用来算「加载多久了」。
        # 一旦离开 loading 就清空，下次重新计时。
        # 背景：2026-11-29 23:56 媒体重建后连续 9 次 loading、位置卡住 5 分钟，
        # 最后播放帧消失 —— 原来 plan_action("loading") 只会干等。
        loading_since: float | None = None

        def emit(kind: str, **extra: Any) -> None:
            if on_event:
                on_event({"kind": kind, "at": round(time.monotonic() - started), **extra})

        # Q20 取证：只记上报的**状态码**，不记 URL 参数、不记响应体（它们含 SessionId/StudentId）。
        # 2026-10-29 实测：正常上报返回 200；若会话失效能直接看到 302/500，一眼分辨“谁的问题”。
        reports: list[dict[str, Any]] = []

        def on_response(resp: Any) -> None:
            try:
                if "updateTime" not in (resp.url or ""):
                    return
                reports.append({"at": round(time.monotonic() - started), "status": resp.status})
                del reports[:-200]
                if resp.status not in (200, 204, 304):
                    emit("report_bad", status=resp.status, total=len(reports))
            except Exception:                              # noqa: BLE001
                pass

        try:
            self.page.on("response", on_response)
        except Exception:                                  # noqa: BLE001
            pass

        while time.monotonic() < watch_until:
            now = time.monotonic()

            # 会话失效必须先认出来（Q20）：掉登录时整页被踢到 Login.aspx/Loginb.aspx，
            # 播放帧和列表帧一起消失 → 采样全 null → 只能得到 `unknown`，守播会**静默**转圈
            # 到总超时（2026-10-29 12:49 实测）。掉登录不是“页面慢”，必须立即报出去。
            if at_login_page(self.page.url):
                emit("session_lost", url=shorten_url(self.page.url), reports=report_summary(reports))
                return {"result": "session_lost", "seconds": now - started,
                        "reloads": self._reloads, "rebuilds": rebuilds, "last_row": last_row,
                        "reports": report_summary(reports)}

            sample = self.sample_player()
            state = classify(sample, prev, now - prev_at)
            since_reload = None if self._last_reload is None else now - self._last_reload
            # loading 持续时长（2026-11-30）：进入 loading 记起点，离开就清。
            if state == "loading":
                if loading_since is None:
                    loading_since = now
                loading_seconds = now - loading_since
            else:
                if loading_since is not None:
                    # 离开 loading（恢复播放 / 变成 rebuild 等）→ 重置计时
                    loading_since = None
                loading_seconds = None
            action = plan_action(state, reloads=self._reloads,
                                 seconds_since_reload=since_reload,
                                 loading_seconds=loading_seconds)
            emit(state, action=action, t=sample.get("t"), d=sample.get("d"))

            if state == "rebuild":
                rebuilds += 1
            if action == "play":
                # C2/C5：拉回一次可以，反复拉回就是异常，转人工而不是硬刷 play
                if pause_recoveries >= MAX_PAUSE_RECOVERIES:
                    emit("give_up", reason="paused_too_often", recoveries=pause_recoveries)
                    return {"result": "escalate", "seconds": now - started,
                            "reloads": self._reloads, "rebuilds": rebuilds, "last_row": last_row}
                pause_recoveries += 1
                self.play()
            elif action == "foreground":
                self.ensure_foreground()
            elif action == "reload":
                self.reload_player()
            elif action == "escalate":
                # 视频播完是**正常边界**，不是异常：`ended` 后站点 `stopLoop()`（实测 m_time 冻在 2816）。
                # 只要列表已达“要求”（即便够不着余量线），就按达标收工——没东西可再播了。
                if state == "ended":
                    # 累计 ended 呆的总时长（跨补播也算），超上限就退出（防死循环，2026-11-04）
                    if ended_since is None:
                        ended_since = now
                    ended_total = now - ended_since
                    if ended_total >= ENDED_TOTAL_MAX_SECONDS:
                        emit("ended_give_up", row=last_row, waited=round(ended_total),
                             replays=replays, done=(last_row or {}).get("done_minutes"),
                             need=(last_row or {}).get("required_minutes"))
                        return {"result": "escalate", "seconds": now - started,
                                "reloads": self._reloads, "rebuilds": rebuilds,
                                "last_row": last_row, "replays": replays,
                                "reason": "ended_too_long"}
                    # 1.7 的“19/20”其实是**快照过期**：ended 时用的是 1 分钟前的回读值。
                    # 1.8 复验：ended 瞬间 fresh 回读就到 20/20 done（`settled=0`）⇒ 必须立即回读。
                    # 若仍差，进 `ENDED_SETTLE_SECONDS` 等待期（果真有落库延迟也兜得住），再考虑补播。
                    if ended_at is None:
                        ended_at = now
                        emit("ended_short", row=last_row, settle=ENDED_SETTLE_SECONDS)
                    if now >= next_read:
                        fresh = self.read_row(section_id)
                        next_read = now + 60.0
                        # 读不到行（列表帧消失等）时不拿旧值下结论，继续等下一拍
                        if fresh is not None:
                            last_row = fresh
                            emit("progress", status=section_status(last_row), row=last_row, fresh=True)
                            # ⚠ 2026-11-29：补播后第一次 fresh 回读就比一次学时。
                            # 涨 0 = 补播无效（没真的从 0 播 / 平台没记账）→ 立刻停，
                            # 不要白等 240 秒、更不要白补第 2/3 次。
                            if replay_before is not None and replays > 0:
                                now_done = last_row.get("done_minutes")
                                if isinstance(now_done, int) and now_done <= replay_before:
                                    emit("replay_ineffective", before=replay_before,
                                         after=now_done, replay=replays)
                                    return {"result": "escalate",
                                            "seconds": now - started,
                                            "reloads": self._reloads,
                                            "rebuilds": rebuilds,
                                            "last_row": last_row,
                                            "reason": "replay_no_gain",
                                            "replays": replays}
                                replay_before = None        # 涨了，后续不再重复比
                            if meets_required(last_row):
                                emit("ended_reached", row=last_row, settled=round(now - ended_at))
                                return {"result": "done", "seconds": now - started,
                                        "reloads": self._reloads, "rebuilds": rebuilds,
                                        "last_row": last_row, "reason": "ended_at_required",
                                        "replays": replays}
                    if now - ended_at < ENDED_SETTLE_SECONDS:
                        continue
                    # 等过了仍不够（1.7 的 19/20 真差）：重播补上（Q12 证明是增量记账），
                    # 在补播窗口内一旦达标立即收工。
                    if should_replay(last_row, replays, max_replays):
                        # ⚠ 2026-11-29 用户要求「补播的如果是 1 次没涨就要查原因，
                        #   为什么要连续 2 次没涨才停」—— 采纳：**1 次没涨立刻停**。
                        #
                        # 判据：补播前记下 done_minutes，下一次 fresh 回读比一次；
                        # `after <= before` 就是补播无效（视频没真的从 0 播，或平台没记账），
                        # 立刻 escalate 并报 `replay_no_gain`，不再白等 240 秒、不再白补第 2/3 次。
                        replay_before = (last_row or {}).get("done_minutes")
                        replays += 1
                        emit("replay_short", row=last_row, replay=replays,
                             limit=max_replays, before=replay_before)
                        # ⚠ 2026-11-29 诊断（用户要求「加日志诊断，你查看」）：
                        # 补播前后各抓一次播放器细节，定位「为什么补播后位置不归零」。
                        # 纯只读，不动播放。
                        emit("probe", stage="before_reload",
                             detail=self.probe_player_detail())
                        # ⚠ 2026-11-29 修根因：必须用 `replay_from_start()`
                        #   （先清续播 cookie 再重载），不能用裸 `reload_player()`。
                        #   原因见 `clear_resume_cookie()` 的 docstring：
                        #   续播点存在 cookie 里（键名=节ID），重载后页面会 seek 回结尾
                        #   → 一开就 ended → 补播必然失败。
                        if self.replay_from_start(section_id):
                            # 重载后、play() 前 —— 看新页面是否真的从 0 开始
                            emit("probe", stage="after_reload",
                                 detail=self.probe_player_detail())
                            self.play()
                            # play() 之后 2 秒再抓一次，看是否真的动起来了
                            self.page.wait_for_timeout(2000)
                            emit("probe", stage="after_play",
                                 detail=self.probe_player_detail())
                            prev, prev_at = None, now          # t 归零，不清基线会被判 rebuild
                            last_updates, last_update_at = None, now
                            ended_at = None
                            # ⚠ **不重置 `ended_since`**：补播若没真的播起来（又立刻 ended），
                            # 累计要接着算，否则等待期无限重来（2026-11-04 的死循环）。
                            # 真的播起来了会走 `state == "ok"` 重置。
                            next_read = now + 10.0
                            watch_until = min(watch_until, now + REPLAY_WINDOW_SECONDS)
                            continue
                        emit("replay_failed", replay=replays)
                return {"result": "escalate", "seconds": now - started,
                        "reloads": self._reloads, "rebuilds": rebuilds, "last_row": last_row,
                        "replays": replays}

            if state == "ok":
                pause_recoveries = 0        # 真正在走就把计数清零，避免历史上偶发暂停把配额吃掉
                # 视频重新走起来了，ended 累计从头算（否则补播成功播几秒就被旧累计判超时）
                ended_since = None
            self.mute()                     # 重载后 video 是新元素，静音要每次重设

            if sample:
                prev, prev_at = sample, now

                # **心跳**（2026-11-04 用户问「这个跳动的周期是多长，原来是有的」）：
                # `progress` 行要**回读列表**才知道平台的学时，间隔是
                # `read_progress_every`（默认 5 分钟，距达标 ≤10 分钟才降到 60 秒）
                # —— 所以日志看着像「不动」。
                #
                # 但页面自己的计时器（`m_time`，墙钟）**每采样都有**，零平台开销。
                # 每 30 秒发一行 `tick`，用户就能看出「在走」，不必等 5 分钟。
                #
                # ⚠ **不能拿「clock 变了」当触发条件**（2026-11-05 复核发现）：
                # `m_time` **每秒都在涨**，于是每次采样都命中「变了」分支、
                # 把 `last_tick_at` 一直刷新 → `elif` 永远不成立 → **tick 永不发出**。
                # 正确做法：只按**时间间隔**发；`clock` 仅用于判断「是不是真的在走」
                # （计时器不动 = 视频停了/卡了，不发心跳，留给 `no_report`/`stalled` 报）。
                clock = sample.get("clock")
                if isinstance(clock, int) and clock >= 0:
                    if last_clock is not None and clock == last_clock:
                        last_tick_at = now          # 没在走：不刷新心跳基准
                    elif now - last_tick_at >= 30:
                        last_tick_at = now
                        # ⚠ **tick 要带完整播放状态**（2026-11-08 用户要求「视频播放问题先看日志」）：
                        # 原来只带 clock/t/updates，于是「视频到底动没动」只能靠猜 ——
                        # `clock` 是页面墙钟，哪怕 `<video>` 卡住它也照涨，不能证明画面在播。
                        # 现在把采样里的 `paused` / `d` / `ended` / `hidden` 一起打进日志：
                        #   t 递增 + paused=False + updates 递增 ⇒ 真在播且在上报；
                        #   t 不动 + paused=True/ended    ⇒ 没在播（或播完）。
                        # **只加事件字段，不改判定逻辑**（classify/plan_action 一行不动），
                        # 所以不会改变任何播放行为；纯粹让日志能自证。
                        emit("tick", clock=clock, t=sample.get("t"),
                             d=sample.get("d"), paused=sample.get("paused"),
                             ended=sample.get("ended"), hidden=sample.get("hidden"),
                             updates=sample.get("updates"))
                    last_clock = clock

                # 上报节奏（Q16）：计时不看网络，但**记账看网络**——断网时 `m_time` 照走、
                # 那一分钟的 `updateTime` 却丢了。页面每上报一次就多一个带该 src 的 script，
                # 所以这个计数不涨就是在白学，必须告警而不是静默继续。
                ups = sample.get("updates")
                if isinstance(ups, int):
                    if last_updates is None or ups != last_updates:
                        if last_updates is not None:
                            # 记一次真实间隔（只在真有"变化"时算）
                            gap = now - last_update_at
                            if gap > 0:
                                update_intervals.append(gap)
                                # 只留最近几次，避免早期抖动永久影响阈值
                                del update_intervals[:-NO_REPORT_INTERVAL_SAMPLES]
                        last_updates, last_update_at = ups, now
                    elif now - last_update_at >= report_stale_threshold(
                            update_intervals, started_at=started, now=now):
                        # ⚠ 2026-11-28：带上「学时到底有没有涨」的证据。
                        # 原来只报 stale/updates，日志文案直接断言"学时没在入账"，
                        # 而实测那只是上报慢；同期 progress 显示节数在涨。
                        ev = _no_report_evidence(last_row, prev_row_for_evidence)
                        emit("no_report", stale=round(now - last_update_at), updates=ups,
                             reports=report_summary(reports), **ev)
                        last_update_at = now          # 每过一个阈值最多报一次，不刷屏

            if now >= next_read:
                prev_row_for_evidence = last_row      # 留旧值给 no_report 做对比
                last_row = self.read_row(section_id)
                status = section_status(last_row or {})
                emit("progress", status=status, row=last_row)
                # 达标线带余量：平台侧“已完成”与“学时列”会差一分钟，卡在刚好等于要求时
                # 一旦最后一条上报丢了就永远差 1 分钟（C11）。
                done_n = (last_row or {}).get("done_minutes")
                need_n = (last_row or {}).get("required_minutes")
                enough = enough_with_margin(last_row or {}, margin_minutes)
                # 补播阶段放宽到“要求”：重播只为补回丢掉的那一分钟，不该再追余量（1.7 就 20 分时长）。
                if enough or (status == "done" and margin_minutes <= 0) \
                        or (replays > 0 and meets_required(last_row or {})):
                    if status != "done" and enough:
                        emit("margin_reached", done=done_n, need=need_n, margin=margin_minutes)
                    if replays > 0 and not enough:
                        emit("replay_filled", row=last_row, replays=replays)
                    return {"result": "done", "seconds": now - started,
                            "reloads": self._reloads, "rebuilds": rebuilds, "last_row": last_row,
                            "replays": replays}
                # 收尾阶段加密回读：距目标不足 10 分钟时改每 60 秒读一次，
                # 否则 5 分钟一回读会把超跑余量拖成“多跑 5~7 分钟”（36 节就是白跑 4 小时）。
                read_every = read_progress_every
                if isinstance(done_n, int) and isinstance(need_n, int) and done_n >= need_n - 10:
                    read_every = min(read_progress_every, 60.0)
                next_read = now + read_every

            self.page.wait_for_timeout(interval * 1000)

        return {"result": "timeout", "seconds": time.monotonic() - started,
                "reloads": self._reloads, "rebuilds": rebuilds, "last_row": last_row}
