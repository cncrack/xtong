# 2026-11-30-01 选 test 却启动林鑫阳（勾选 ≠ 选中）+ loading 超时重载

> 用户 2026-11-30：
> ① 「查看日志为何播放窗口关掉了」
> ② 「播放器窗口没有弹出播放，怎么计学时」
> ③ 「我选择的是 TEST 账号，点击登录，怎么是把第一个账号林鑫阳登陆呢」
> ④ 「按你建议处理」（方案 A + B）

---

## ① 问题一：播放窗口为什么关了（查日志）

2026-11-29 23:56 日志时间线：

```
23:55:56  stalled                      ← 视频卡顿
23:56:02  tick 视频 2593/3253s          ← 短暂恢复
23:56:32  rebuild                      ← 媒体重建
23:56:32  tick 视频 0s · 页面计时 0 秒   ← 重建后归零
23:57:02  loading                      ← 之后连续 9 次 loading
...       位置卡在 2592 不动 5 分钟
00:01:10  unknown                      ← 播放帧彻底消失
```

**根因**：视频源加载失败（`stalled` → `rebuild` → 一直 `loading`），
而 `plan_action("loading")` 一律返回 `wait`（干等）—— **白等 5 分钟，最后播放帧没了**。

## ② 改法一：loading 超时主动重载

```python
LOADING_TIMEOUT_SECONDS = 90   # 新常量

# plan_action 里
if state == "loading":
    if loading_seconds < LOADING_TIMEOUT_SECONDS:
        return "wait"           # 正常加载范围内，等
    # 超时 → 与 rebuild/stalled 同一套恢复（重载 + 冷却 + 次数上限）
    if reloads >= MAX_RECOVERIES_PER_SECTION:
        return "escalate"
    if seconds_since_reload < RELOAD_COOLDOWN_SECONDS:
        return "wait"
    return "reload"
```

`watch()` 里加 `loading_since` 记录起点、离开 loading 就清空。

**为什么 90 秒**：正常从 loading 到有画面实测 10~30 秒，3 倍余量。

## ③ 问题二：选 test 却启动林鑫阳（真 bug）

用户：「我选择的是 TEST 账号，点击登录，怎么是把第一个账号林鑫阳登陆呢」

**操作记录实证**：
```
2026-11-30 00:14:28 | default | browser-start | 面板启动 Chrome（端口 9222，交互式任务）
```

### 根因：面板有两套「选择」，用户以为是同一个

| 概念 | 变量 | 谁在用 |
|---|---|---|
| **勾选**（复选框）| `SEL`（Set）| **只**喂给批量操作 |
| **当前选中**（点账号行）| `LABEL` | 单账号按钮（启动/停止/检查/恢复/重登）|

用户勾了 `test` 但**没点账号行** → `LABEL` 还是 `default`
→ `browserLabel()` 返回 `default` → 启动 9222。

### 改法 A：`browserLabel()` 勾选优先

```javascript
function browserLabel() {
  if (SEL && SEL.size === 1) return [...SEL][0];   // 勾了恰好 1 个 → 用它
  return HOVER_LABEL || LABEL;                     // 否则原行为
}
```

**只改这一个函数，6 个调用点全部受益**（启动/停止/检查/恢复/重登）。

**为什么勾 ≥2 个时不用**：多账号该走批量按钮，单账号按钮不该擅自挑一个。

### 改法 B：按钮上直接写清操作谁

```
改前：「启动并登录」            ← 看不出是哪个账号
改后：「启动 test（端口 9233）」 ← 一眼确认
```

## ④ 为什么这样改（风险）

| 潜在后果 | 风险 | 排除方法 |
|---|---|---|
| 改 `browserLabel()` 影响 6 个按钮 | **中** | 只在 `SEL.size === 1` 时改变行为；勾 0/≥2 个保持原样，有测试锁 |
| 按钮文案变长挤坏布局 | 中 | 只在勾 1 个时加名字；批量栏的布局约束（2026-11-06）不动 |
| loading 重载变成重载风暴 | 中 | 与 `rebuild`/`stalled` 共用「冷却 + 次数上限」，有测试锁 |

## ⑤ 改后效果

| 场景 | 改前 | 改后 |
|---|---|---|
| 勾选 test → 点「启动并登录」| 启动 **default（9222）** | 启动 **test（9233）** |
| 按钮显示 | 「启动并登录」 | **「启动 test（端口 9233）」** |
| 视频加载卡死 | 干等 5 分钟 → 播放帧消失 | **90 秒后自动重载** |

**测试**：新增 `test_gxks_loading_timeout.py`（8 条）+
`test_gxks_browser_label_selection.py`（5 条）。
`pytest` 1547 → **1560 全绿**。

## 交接块

- **进行中**：无
- **下一步第一个动作**：重启面板（loading 超时 + 选择修复均需生效）→
  验证 ①勾选 test 后按钮显示「启动 test」②启动的是 9233
- **阻塞点**：无
