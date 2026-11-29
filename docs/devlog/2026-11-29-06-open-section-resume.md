# 2026-11-29-06 开节时清理「结尾续播点」（方案 A）—— 实测达标 54/52

> 用户 19:41 实拍：「播放器开始就是暂停的，没有实际在播放，查一下原因」
> 用户 19:52：「按 A 执行」
> 用户 20:16：「整理会话，记录」

---

## ① 原因/问题

用户 19:41 启动 test 账号学 `5.2 信息化作战平台`（节 1319），
日志显示「开播: True」，**但画面一直不动**。

探针实测（19:41:46 与 19:42:06 两次一致）：

```json
{
  "t": 3715, "d": 3715,        ← 位置在结尾
  "paused": true, "ended": true, ← 暂停且已「播完」
  "m_time": 1,                  ← 页面计时只有 1 秒
  "playFlag": false,            ← 播放标志关闭
  "readyState": 4               ← 视频完全就绪（不是没加载）
}
```

**视频一打开就在结尾 → 立刻 ended → 画面不动、学时不动。**

## ② 根因

**又是续播 cookie**（同一个机制，第三次出现）：

上次播到 3715（结尾）但学时只记 32/52，cookie 记着 3715；
进页时 `myload()` seek 回去（`gaoxiaokaoshi.md` §2.10 第 7/16 条）。

**昨天的修复（`replay_from_start`）只覆盖「补播」场景，没覆盖「重新打开一节」。**

## ③ 怎么改（方案 A，用户拍板）

在 `open_section()` 开头加判断：**续播点已经在结尾就清掉 cookie，从头播。**

```python
def open_section(self, section_id):
    self.clear_resume_cookie_if_at_end(section_id)   # ← 新增，在点「开始学习」之前
    ...

def clear_resume_cookie_if_at_end(self, section_id):
    point = self.resume_point(section_id)            # 读 cookie 值
    dur = self._last_duration                        # 上次采样记住的总长
    at_end = point >= (dur - 10) if dur else point >= 3600
    if at_end:
        self.clear_resume_cookie(section_id)
```

### 关键设计：只在「已到结尾」时清

| 情况 | 处理 | 理由 |
|---|---|---|
| 续播点在结尾（3715/3715） | **清掉，从头播** | 不清就一开即 ended |
| 学到一半（1000/3715） | **保留，正常续播** | 62 分钟的节不该每次重播 |
| 没有 cookie | 什么都不做 | |

**容差 10 秒**：`point >= dur - 10` 都算「已播完」。
**未知 duration 时保守判**：`point >= 3600`（1 小时）才算结尾。

### 顺带加的：`_last_duration`

`clear_resume_cookie_if_at_end` 要在「播放帧还没打开」时判断，
那时读不到 `duration`。所以在 `sample_player()` 里记住最近一次的 `d`，
供下次判断用（同一节重复学时段长不变）。

## ④ 为什么这样改（风险）

| 潜在后果 | 风险 | 排除方法 |
|---|---|---|
| 误清正常续播点 → 每节从头播 | **中** | 只在 `point >= dur - 10` 时清；有 4 条测试覆盖（结尾/中途/无cookie/未知dur）|
| 只删该节 cookie，误伤登录态 | 高 | 用 `clear_cookies(name=节ID)` 精准删；有测试断言只删了 `1319` |
| `_last_duration` 未初始化 | 中 | 已在 `__init__` 预置，用 `getattr` 兜底 |
| `_log` 不存在（我第一版写了 `_log.info`）| 中 | 文件里没有 logger → 改用 `print`，与其它地方一致 |

## ⑤ 改后效果（**实测达标**）

### 修复前（19:41）
```
t=3715 paused=true ended=true m_time=1   ← 画面不动
学时 32/52 卡住
```

### 修复后（19:49 起持续观察）
```
[19:49:42] 学时 32/52 | 位置 202/3715s paused=False ended=False m_time=82  updates=0
[19:51:42] 学时 32/52 | 位置 322s     m_time=203 updates=1
[19:53:42] 学时 32/52 | 位置 442s     m_time=323 updates=2
[19:55:43] 学时 36/52 | 位置 563s     m_time=443 updates=3   ← 学时开始涨
[19:57:43] 学时 36/52 | 位置 683s     m_time=564 updates=4
...
[20:16:38] 学时 54/52 ✅ | 位置 107/3554s（已切下一轮）
```

**从 0 开始播、学时正常累计、最终 54/52 达标。**

**测试**：新增 `test_gxks_open_section_resume.py`（7 条）。
`pytest` 1540 → **1547 全绿**。

## ⑥ 测试写法上踩的坑（记录）

`test_open_section_calls_guard_first` **改了三版**：

| 版本 | 做法 | 为什么失败 |
|---|---|---|
| v1 | `split("def open_section")[1].split("def ")` | docstring 里就有 `def` 字样 |
| v2 | 跳过三引号块后比 index | `showframe` 只出现在 docstring 与 JS 字符串里（都被跳过）→ 找不到 |
| **v3** | **行为验证**：假 frame/page 跑一次 `open_section()`，记录调用顺序 | ✅ 通过 |

**教训**：验证「调用顺序」不要靠源码字符串定位，**用假对象跑一次最可靠**。

## 交接块

- **进行中**：无
- **下一步第一个动作**：提交本轮（方案 A）+ 收尾
- **阻塞点**：无
