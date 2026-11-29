"""做练习必须拿账号锁（2026-11-29 用户指出）。

## 用户原话

「一个账号是不能启动 2 个进程，一个看视频，一个来学习的」
「这个肯定是可以的（不同账号），那是不同的账号，启动不同的进程」

## 原先的漏洞

`run_gxks.py`（看视频）从 2026-11-07 就拿了 `locks`；
**`gxks_work.py`（做练习）一直没拿** —— 于是同账号「看视频 + 做练习」能双开，
两个 Playwright 同时操作同一个 Chrome，互相冲掉播放/页面。

`PLAN-GXKS` §7.3 硬约束第 1 条：「账号级会话锁：一账号一进程一会话」。
`locks.py` docstring：「同账号两路心跳是最强的机器指纹」。
devlog `2026-11-06-05` 还假设「练习被账号锁挡住」—— 实际没有。

## 锁的键是账号 label

所以**不同账号仍可并行**（test 看视频 + default 做练习），这是用户明确允许的。
"""

from __future__ import annotations

from pathlib import Path

WORK = (Path(__file__).resolve().parents[1] / "scripts" / "gxks_work.py").read_text(
    encoding="utf-8")
RUN = (Path(__file__).resolve().parents[1] / "scripts" / "run_gxks.py").read_text(
    encoding="utf-8")


def test_work_acquires_lock():
    """gxks_work.py 必须拿锁。"""
    assert "glocks.holder(" in WORK
    assert "glocks.acquire(" in WORK


def test_work_releases_via_atexit():
    """收尾必须 atexit 释放（本函数多处 return，逐个补必漏）。"""
    assert "atexit.register(glocks.release" in WORK


def test_work_lock_key_is_label():
    """锁的键必须是账号 label（这样不同账号能并行）。"""
    assert "glocks.acquire(settings.data_dir, label)" in WORK
    assert "glocks.holder(settings.data_dir, label)" in WORK


def test_work_lock_before_browser():
    """拿锁必须在打开浏览器之前（双开时不该先访问平台）。

    ⚠ 必须只在 **main() 内部**比位置：文件里另有一处 `open_session` 在
    `_await_confirm_and_reclaim()` 里（等确认后才连判分页），它在 main 之前，
    按全文比会把那颗当基准，测试就变成假失败。
    """
    main_seg = WORK.split("def main()", 1)[1]
    lock_at = main_seg.index("glocks.holder(")
    browser_at = main_seg.index("gbrowser.open_session(")
    assert lock_at < browser_at, "必须先拿锁再开浏览器（最小访问原则）"


def test_work_skip_message_is_clear():
    """被挡住时要明确说清原因，而不是静默退出。"""
    assert "已有任务在跑" in WORK
    assert "不能同时看视频 + 做练习" in WORK


def test_run_gxks_also_has_lock():
    """两个脚本用同一套锁（口径一致，AGENTS 要求）。"""
    assert "glocks.holder(" in RUN
    assert "glocks.acquire(" in RUN
