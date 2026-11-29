# 2026-11-29-04 补播根因（续播 cookie）+ 账号锁 + UI 拦截

> 用户 2026-11-29：
> ① 「这节 1319（10/52）需要完成学习，查原因呀，我不是前面说要用探针来进行查原因吗，
>    参考先前处理的代码，不要把原来能用的改坏了」
> ② 「一个账号是不能启动 2 个进程，一个看视频，一个来学习的」
> ③ 「这个肯定是可以的（不同账号），那是不同的账号，启动不同的进程」
> ④ 「你的方案，是否有按我们先前的项目约定处理。如果有就开始 1,2,3」

---

## 一、① 原因/问题：补播为什么永远失败

`5.2 信息化作战平台`（节 1319）：视频 3715 秒（62 分钟），平台只记 10 分钟，
要求 52 分钟。补播后**一开就 ended**，学时永远补不上。

**历史日志证据**（`gxks-study-test-20261128-210742.log`）：

```
01:23:55  replay_short 视频播完但只 10/52 → 第 1/1 次补播
01:24:00  tick 视频 3714/3715s · 播放中 · 上报 0 次 · 页面计时 0 秒
                    ↑ 位置仍在结尾        ↑ m_time 归零（页面确实重载了）
01:24:30  ended     ← 26 秒后又结束
```

`页面计时 0 秒` 证明页面**真的重载了**，但**播放位置没有归零**。

## 二、② 根因：平台的续播 cookie

`docs/gxks/gaoxiaokaoshi.md` §2.10 第 7、16 条实测（早就在文档里，我没先查）：

> **第 7 条**：续播点写在 **cookie**（**键名就是节 ID**，值 = 当前秒），
> `setTimes()` 每秒刷新，有效期 **10 天**；进页时 `getCookie(节ID)` 命中就 `player.seek()`
>
> **第 16 条**：页面里 `seek` **只有 1 处用途**：`myload()` 首次 play 时
> 读续播 cookie 并 `player.seek()`（`_init==0` 只执行一次）

**所以：补播 = `reload_player()` 重载页面 → 页面读 cookie → seek 回 3714（结尾）→ 立刻 ended。**

**补播在机制上就不可能成功** —— 它必然从上次结束的位置继续。

## 三、③ 怎么改

### 改动 1：补播前清续播 cookie

```python
def clear_resume_cookie(self, section_id) -> bool:
    """只删这一节的续播 cookie（键名 = 节 ID）。"""
    self.page.context.clear_cookies(name=str(section_id))

def replay_from_start(self, section_id) -> bool:
    self.clear_resume_cookie(section_id)   # 先清
    return self.reload_player()            # 再重载
```

补播调用点从 `reload_player()` 改成 `replay_from_start(section_id)`。

**⚠ 关键区分**：**重建恢复（L1123）仍用裸 `reload_player()`** ——
那种场景要**从原位置续播**，清了 cookie 反而变成从头重放。有测试锁住这个区分。

### 改动 2：做练习加账号锁

`gxks_work.py` 之前**完全没拿 `locks`**（`run_gxks.py` 从 2026-11-07 就拿了）。
于是「同账号看视频 + 做练习」能双开，两个 Playwright 抢同一个 Chrome。

照抄 `run_gxks.py` 的模式：

```python
held_by = glocks.holder(settings.data_dir, label)
if held_by is not None:
    print(f"[SKIP] 账号 {label} 已有任务在跑（{glocks.describe(held_by)}）→ 不重复开做练习")
    return EXIT_FAIL
_locked, _holder = glocks.acquire(settings.data_dir, label)
atexit.register(glocks.release, settings.data_dir, label)
```

**锁的键是账号 `label`** → **不同账号仍可并行**（用户确认：test 看视频 +
default 做练习是允许的）。

### 改动 3：UI 提前拦截

后端拦得住，但「点了才被拒」体验差。面板里该账号有 `study` 任务在跑时，
「做练习」按钮置灰并在 `title` 说明原因。

**双保险**：UI 只是提示，**真正拦截仍靠后端锁**（用户可能绕过界面）。

### 改动 4：诊断日志（保留，供以后排查）

`probe_player_detail()` + 补播前后 3 个 `emit("probe", ...)`：
记录 `currentTime / duration / paused / ended / readyState / networkState /
seekableEnd / MediaError.code / m_time`。**纯只读，不 play、不 seek、不改 DOM。**

## 四、④ 为什么这样改（风险评估）

| 改动 | 潜在后果 | 风险 | 排除方法 |
|---|---|---|---|
| 清 cookie | 误删登录态 → 整轮白跑 | **原本高** | 用 `clear_cookies(name=节ID)` **精准删**，不做「全量读出→过滤→写回」（后者并发写入会丢 cookie）|
| 清 cookie | 平台发现异常 | 低 | 浏览器正常行为；且只删自己那一条 |
| 改补播路径 | 影响重建恢复 | **中** | **重建恢复保持裸 `reload_player()`**，有测试锁住两者不许混 |
| 加账号锁 | 挡住正常操作 | 低 | 锁键是 label，不同账号不受影响；复用 `run_gxks.py` 用了一年的同一套 |
| UI 置灰 | 变量名写错导致渲染崩 | **中** | 我第一版写成 `SEC_LABEL`（不存在）→ 已改正为真实的 `LABEL`，并用 `typeof` 兜一层；有测试防再写错 |

## 五、⑤ 改后效果

| 项 | 改前 | 改后 |
|---|---|---|
| 补播 | 必然失败（seek 回结尾，26 秒又 ended）| 清 cookie 后从 0 播放 |
| 同账号看视频 + 做练习 | 允许（双开抢浏览器）| **拒绝**，明确提示 |
| 不同账号并行 | 允许 | **仍允许** |
| 补播诊断 | 只有 `t/d/paused/ended` | 加 `readyState/networkState/seekableEnd/err/m_time` |

**测试**：新增 `test_gxks_resume_cookie.py`（7 条）+ `test_gxks_account_lock.py`（6 条）
+ `test_gxks_work_button_guard.py`（4 条）。
`pytest` 1516 → **1533 全绿**。

## 六、尚未解释的一件事（如实记录）

**「平台只记 10 分钟」这个现象，本次没有解释。**

用户今天手动播放时，学时从 10 分钟涨到 **14 分钟 → 32 分钟**（正常累计），
**证明平台是可以累计的**，所以昨晚的 10 分钟不是平台限制。

**待查**：昨晚 62 分钟播放过程中，上报 29 次却只记 10 分钟，原因未明。
可能与「中途某种状态」有关，需要下次遇到时抓 `updateTime.ashx` 的参数对比。

## 交接块

- **进行中**：无
- **下一步第一个动作**：重启面板（UI 与锁变化需生效）→ 验证
  ① 同账号看视频时「做练习」按钮置灰 ② 补播是否真的从 0 开始
- **阻塞点**：补播效果需要真实播放环境验证（要一节「视频播完但学时不够」的节）
