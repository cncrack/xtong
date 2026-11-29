"""探针：查某节「播了很久但学时没涨」。

## 用户要求（2026-11-29）

> 「这节需要完成学习，查原因呀，我不是前面说要用探针来进行查原因吗，
>  参考先前处理的代码，不要把原来能用的改坏了」

## 要查什么（只读，不改播放）

① 列表页现在给 1319 报的 done/required 是多少（权威值）
② 这节的视频时长是多少（`duration`）—— 如果视频本身只有 10 分钟内容，
   那"播 62 分钟"就是假象
③ `updateTime.ashx` 请求的**真实参数**（`Mins` / `pTime` / `StydyTime`）——
   平台按这些记账；如果 `Mins` 一直是 1、`pTime` 不涨，就是平台侧没认

⚠ 严格只读：
   - 不调用 play / pause / seek
   - 不 reload
   - 只 querySelector 与读属性、只读列表行的文本
"""
import json
import os
import sys

os.environ["TMP"] = r"E:\xxt-gxks\data\tmp\pw-artifacts"
os.environ["TEMP"] = os.environ["TMP"]
sys.path.insert(0, "src")

from xxt.adapters.gxks import browser, selectors
from xxt.config import Settings, find_project_root

SECTION = sys.argv[1] if len(sys.argv) > 1 else "1319"
s = Settings(root=find_project_root())

sess = browser.open_session(s, label="test", port=9233, require_list=False)
pg = sess.page
print("顶层 URL:", pg.url[:130])
print()

# ---------- ① 列表里 1319 的权威值 ----------
print("=" * 60)
print("① 列表页里 1319 的当前值")
print("=" * 60)
list_frame = None
for f in pg.frames:
    if selectors.LIST_PATH in (f.url or ""):
        list_frame = f
        break
if list_frame is None:
    print("  ❌ 没找到列表帧（请确认浏览器停在学习入口）")
else:
    rows = list_frame.evaluate("""(sid) => {
      const out = [];
      document.querySelectorAll('tr').forEach(tr => {
        const tds = [...tr.querySelectorAll('td')].map(td => td.textContent.trim());
        const txt = tds.join(' | ');
        if (txt.includes(sid) || /5\\.2/.test(txt)) out.push(tds);
      });
      return out;
    }""", SECTION)
    for r in rows:
        print("  ", " | ".join(x[:26] for x in r))

# ---------- ② 播放器时长 ----------
print()
print("=" * 60)
print("② 播放器现状（视频时长是关键）")
print("=" * 60)
found = False
for f in pg.frames:
    u = f.url or ""
    if "LibraryStudy" not in u and "StudyDo" not in u:
        continue
    try:
        info = f.evaluate("""() => {
          const vs = [...document.querySelectorAll('video')];
          return {
            n: vs.length,
            m_time: (typeof m_time !== 'undefined') ? m_time : null,
            updates: document.querySelectorAll('script[src*="updateTime.ashx"]').length,
            videos: vs.map(v => ({
              t: Math.round(v.currentTime || 0),
              d: Math.round(v.duration || 0),
              paused: v.paused, ended: v.ended,
              readyState: v.readyState,
            })),
          };
        }""")
        print("  帧:", u[:90])
        print("  ", json.dumps(info, ensure_ascii=False))
        found = True
    except Exception as exc:
        print("  取值失败:", str(exc)[:70])
if not found:
    print("  （当前没在播放页 —— 属正常，脚本已退出）")

# ---------- ③ 页面里 updateTime 的历史 script ----------
print()
print("=" * 60)
print("③ 页面里 updateTime script 的 src（看上报参数）")
print("=" * 60)
for f in pg.frames:
    u = f.url or ""
    if "LibraryStudy" not in u and "StudyDo" not in u:
        continue
    try:
        srcs = f.evaluate("""() => {
          return [...document.querySelectorAll('script[src*="updateTime.ashx"]')]
                 .map(s => s.src);
        }""")
        for src in srcs[-6:]:
            print("  ", src[:200])
    except Exception as exc:
        print("  取值失败:", str(exc)[:70])

sess.close()
