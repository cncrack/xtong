"""守一节：盯到学时达标为止（保活 / 重建恢复 / 回读判定 / 达标即停）。

用法（面板已开、Chrome 已登录、9222 在）：

    .venv\\Scripts\\python.exe scripts/watch_gxks.py                # 自动挑下一个未完成的节
    .venv\\Scripts\\python.exe scripts/watch_gxks.py --section 1290  # 指定节
    .venv\\Scripts\\python.exe scripts/watch_gxks.py --max-hours 1.5 # 兜底超时

多账号（一账号 = 一份 profile = 一个 Chrome 实例 = 一个调试端口）时，每个账号各跑一个本脚本：

    .venv\\Scripts\\python.exe scripts/watch_gxks.py --port 9301 --label 甲    # 甲同学的窗口
    .venv\\Scripts\\python.exe scripts/watch_gxks.py --port 9302 --label 乙    # 乙同学的窗口

`--label` 只用来给日志命名、区分输出，**不得写真实姓名**（AGENTS.md：代号制）。

判定与动作全部来自 `xxt.adapters.gxks.driver` 的纯函数（`classify/plan_action/section_status`），
本脚本只负责：连浏览器、挑节、打日志、收尾。约束见 PLAN-GXKS §11.13 C1~C9，要点：

- 只认**列表回读**判达标（C4）；页面秒表只用来判断“还在不在走”；
- 媒体重建 → **重载播放页**（C7/Q13），不是继续挂；
- 反复被判 paused → 拉回最多 `MAX_PAUSE_RECOVERIES` 次就转人工（C2）；
- **达标立即停表**（C9：学时按累计播放时长计，多播就是异常数据）；
- 断网不报错、但会停账：`no_report` 事件 = 超过 75 秒没有任何上报，需要人工看网络（Q16）。

日志：`data/debug/watch_gxks_<标签>_<节ID>_<时间戳>.jsonl`（gitignore 内，不进库）。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from xxt.adapters.gxks import driver as gdriver
from xxt.adapters.gxks import selectors

CDP = "http://127.0.0.1:9222"
LOUD_KINDS = {"give_up", "progress", "rebuild", "hidden", "no_report", "margin_reached",
              "probe", "replay_ineffective",
              "session_lost", "report_bad", "ended_reached",
              "replay_short", "replay_filled", "replay_failed", "ended_short",
              "tick"}
QUIET_STATES = {"ok"}


def connect_page(cdp: str = CDP):
    browser = sync_playwright().start().chromium.connect_over_cdp(cdp)
    for ctx in browser.contexts:
        for page in ctx.pages:
            if any(selectors.LIST_PATH in (f.url or "") for f in page.frames):
                return browser, page
    return browser, None


def make_printer(log_path: Path):
    """事件 → jsonl 落盘，同时终端只打印**有意义的变化**（避免每 30 秒刷一行）。

    返回 `(on_event, close)`。连续调度器（`run_gxks.py`）每节换一个日志文件，也用它。
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = log_path.open("a", encoding="utf-8")
    last = {"state": None}

    def on_event(ev: dict) -> None:
        fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        fh.flush()
        kind = ev.get("kind")
        if kind in LOUD_KINDS or (kind not in QUIET_STATES and kind != last["state"]):
            stamp = datetime.now().strftime("%H:%M:%S")
            extra = ""
            if kind == "progress" and ev.get("row"):
                r = ev["row"]
                extra = f" {r.get('done_minutes')}/{r.get('required_minutes')} {r.get('state')}"
            elif kind == "replay_ineffective":
                # 2026-11-29：补播后学时一点没涨 → 立刻停（用户要求「1 次没涨就要查原因」）。
                extra = (f" 补播前 {ev.get('before')} 分 → 补播后 {ev.get('after')} 分"
                         f"（涨 0）→ 补播无效，停止。"
                         f"可能原因：视频没真从 0 播 / 平台没记账 / 需要人工看")
            elif kind == "probe":
                # 播放器诊断（2026-11-29 加）：补播前后各抓一次，定位
                # 「补播后位置不归零 → 一开就 ended → 学时补不上」。
                d = (ev.get("detail") or {})
                v = d.get("video") or {}
                if v:
                    extra = (f" [{ev.get('stage')}] 位置={v.get('t')}/{v.get('d')}s"
                             f" paused={v.get('paused')} ended={v.get('ended')}"
                             f" ready={v.get('readyState')} net={v.get('networkState')}"
                             f" seekEnd={v.get('seekableEnd')}"
                             f" err={v.get('err')} m_time={d.get('m_time')}")
                else:
                    extra = (f" [{ev.get('stage')}] 无 video 元素"
                             f"（帧={d.get('frame')} m_time={d.get('m_time')}）")
            elif kind == "no_report":
                # ⚠ 2026-11-28：原来这里写死「学时没在入账」——**是错的**。
                # 实测上报间隔 1分43秒~2分13秒，攒到 5 分钟才提示；而同期
                # `progress` 的已完成节数在涨（0→4→10→14），学时正常入账。
                # 现在只陈述事实 + 带上 `done_minutes` 证据，让看日志的人自己判断。
                done = ev.get("done_minutes")
                need = ev.get("required_minutes")
                changed = ev.get("done_changed")
                if changed is True:
                    verdict = "但学时在涨，属正常（平台上报本来就不快）"
                elif changed is False:
                    verdict = "学时没涨 → 真的要查网络/会话"
                else:
                    verdict = "学时是否在涨：无对比数据（还没回读过第二次）"
                dur = (f"，学时 {done}/{need}" if done is not None else "")
                extra = (f" 已 {ev.get('stale')}s 无新上报"
                         f"（updates={ev.get('updates')}{dur}）→ {verdict}")
            elif kind == "session_lost":
                rep = ev.get("reports") or {}
                extra = (f" 页面={ev.get('url')} 上报状态={rep.get('by_status')}"
                         f" → 掉登录，学时已停（Q20，需人工重登）")
            elif kind == "report_bad":
                extra = (f" 上报返回 {ev.get('status')}（累计第 {ev.get('total')} 次）"
                         f" → 302=会话已死，5xx=服务端问题")
            elif kind == "ended_reached":
                r = ev.get("row") or {}
                extra = (f" 视频播完且列表 {r.get('done_minutes')}/{r.get('required_minutes')}"
                         f" ≥ 要求 → 按达标收工（时长不够超跑余量）")
            elif kind == "margin_reached":
                extra = (f" 已 {ev.get('done')}/{ev.get('need')} 分钟 ≥ 要求+{ev.get('margin')}"
                         f" → 达标收工（不卡“刚刚好”）")
            elif kind == "ended_short":
                r = ev.get("row") or {}
                extra = (f" 视频播完但列表只 {r.get('done_minutes')}/{r.get('required_minutes')}"
                         f"（快照可能过期）→ 立即 fresh 回读，仍差再等 {ev.get('settle')}s")
            elif kind == "replay_short":
                r = ev.get("row") or {}
                extra = (f" 视频播完但只 {r.get('done_minutes')}/{r.get('required_minutes')}"
                         f" → 第 {ev.get('replay')}/{ev.get('limit')} 次补播（重播是增量记账，Q12）")
            elif kind == "replay_filled":
                r = ev.get("row") or {}
                extra = (f" 补播后 {r.get('done_minutes')}/{r.get('required_minutes')}"
                         f" → 已够要求，收工（不再追余量）")
            elif kind == "replay_failed":
                extra = " 补播重载失败 → 转人工"
            elif kind == "tick":
                # 心跳（2026-11-04）：`progress` 要回读列表才知道平台的学时，
                # 间隔 5 分钟；这里显示页面自己的墙钟计时器 → 一眼看出「在走」。
                #
                # ⚠ **2026-11-08 起带完整播放状态**（用户要求「视频播放问题先看日志」）：
                # 原来只有 `页面计时 N 秒`，但那是**页面墙钟**，视频卡住它也照涨，
                # 证明不了画面在播。现在把 `t/d`（视频进度）、`paused`、`ended`、
                # `hidden`、`updates`（上报次数）都摊开 —— 一行就能判断：
                #   t 递增 + 播放中 + 上报 N 次 = 真在播且入账；
                #   t 不动/已暂停/已播完   = 没在播。
                # 老事件（没有这些字段）仍能兼容显示。
                parts = []
                t, d = ev.get("t"), ev.get("d")
                if t is not None:
                    parts.append(f"视频 {t}/{d}s" if d is not None else f"视频 {t}s")
                p = ev.get("paused")
                if p is True:
                    parts.append("已暂停")
                elif p is False:
                    parts.append("播放中")
                if ev.get("ended") is True:
                    parts.append("已播完")
                if ev.get("hidden") is True:
                    parts.append("页面在后台")
                u = ev.get("updates")
                if u is not None:
                    parts.append(f"上报 {u} 次")
                parts.append(f"页面计时 {ev.get('clock')} 秒")
                extra = " " + " · ".join(parts)
            print(f"[{stamp}] {kind}{extra}", flush=True)
        last["state"] = kind

    def close() -> None:
        fh.close()

    return on_event, close


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--section", default=None, help="节 ID；缺省自动挑下一个未完成的")
    ap.add_argument("--interval", type=float, default=30.0, help="巡检间隔秒")
    ap.add_argument("--max-hours", type=float, default=2.0, help="兜底超时（小时）")
    ap.add_argument("--progress-every", type=float, default=300.0, help="回读列表间隔秒")
    ap.add_argument("--margin", type=int, default=gdriver.OVERRUN_MARGIN_MINUTES,
                    help="超跑余量：学时 ≥ 要求+余量 才停（默认 2 分钟，不要“刚刚好”）")
    ap.add_argument("--port", type=int, default=9222, help="Chrome 调试端口（多账号时一账号一个）")
    ap.add_argument("--label", default="", help="日志标签（如 甲/帐户1）；不得写真实姓名")
    args = ap.parse_args()

    browser, page = connect_page(f"http://127.0.0.1:{args.port}")
    if page is None:
        print("[FAIL] 找不到含列表帧的页面（Chrome 是否已登录？）")
        return 2
    drv = gdriver.GxksDriver(page)

    rows = drv.read_page(min_rows=1, tries=6)["rows"]
    if not rows:
        print("[FAIL] 列表读不到行")
        return 2

    section = args.section
    if section is None:
        frame = drv.player_frame()
        playing = None
        if frame is not None:
            for r in rows:
                if f"Id={r['platform_chapter_id']}" in (frame.url or ""):
                    playing = r
                    break
        # 播放帧里挂着的那节如果**已经达标**，绝不能选它（C9）——
        # 否则每次自动跑都会因为“上一节的播放帧还在”而 SKIP 退出。退回到“下一个未完成”。
        if playing is not None and gdriver.section_status(playing) == "done":
            print(f"播放帧里是已达标的 {playing['platform_chapter_id']}，改挑下一个未完成节")
            playing = None
        picked = playing or gdriver.pick_next_section(rows)
        if picked is None:
            print("列表里没有未完成的节了")
            return 0
        section = str(picked["platform_chapter_id"])

    row = next((r for r in rows if str(r["platform_chapter_id"]) == str(section)), None)
    if row is None:
        print(f"[FAIL] 列表里找不到节 {section}")
        return 2
    status = gdriver.section_status(row)
    target = row["required_minutes"] + args.margin
    print(f"目标节 {row['name']}：{row['done_minutes']}/{row['required_minutes']} 分钟，状态 {row['state']}（{status}）；"
          f"达标线 {target} 分钟（要求 + 余量 {args.margin}）")
    if status == "done":
        # C9：已达标节再播只会把学时堆成异常数据
        print("[SKIP] 该节已达标，不播。换一节或指定别的 --section。")
        return 3

    frame = drv.player_frame()
    if frame is None or f"Id={section}" not in (frame.url or ""):
        print(f"打开 {section} …")
        if not drv.open_section(section):
            print("[FAIL] 打不开播放页")
            return 2
    drv.mute()
    if drv.sample_player().get("paused") is not False:
        print("开播:", drv.play())

    tag = f"{args.label}_" if args.label else ""
    log_path = Path("data/debug") / f"watch_gxks_{tag}{section}_{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    on_event, close_log = make_printer(log_path)

    print(f"开始守播（间隔 {args.interval:.0f}s，回读 {args.progress_every:.0f}s，日志 {log_path.name}）")
    out = drv.watch(section, interval=args.interval, max_seconds=args.max_hours * 3600,
                    read_progress_every=args.progress_every, margin_minutes=args.margin,
                    on_event=on_event)

    close_log()
    final = out.get("last_row") or {}
    print("\n=== 收尾 ===")
    print(f"结果 {out['result']}；用时 {out['seconds'] / 60:.1f} 分钟；重载 {out['reloads']} 次；"
          f"重建 {out['rebuilds']} 次")
    print(f"列表：{final.get('done_minutes')}/{final.get('required_minutes')} {final.get('state')}")
    if out["result"] == "session_lost":
        # Q20：掉登录不能当“超时”收场。学时停在原地、必须人工重登，然后从这节续跑。
        print("⚠ 会话已失效（页面落到登录页）→ 本节已中断。请在该 Chrome 窗口重新登录；"
              "登录后重跑本命令即从这节续播（进度不会丢）。")
        browser.close()
        return 4
    if out["result"] != "session_lost":
        # C10：**任何收场都要离开播放页**。不只是达标——`ended`/`escalate` 时页面仍挂着计时链，
        # 1.1 的 236 分钟就是这么涨出来的。`pause()` 只保证此刻停了，导航走才销毁 `m_time`。
        before = drv.sample_player().get("paused")
        drv.pause()
        page.wait_for_timeout(1500)
        after = drv.sample_player().get("paused")
        print(f"停表检查：paused {before} → {after}")
        drv.leave_player()
        print("已离开播放页（计时链销毁）→ 学时不会再多记（C9/C10）")
    browser.close()
    return 0 if out["result"] == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
