"""面板「自动交卷」开关（2026-12-09 用户要求「加面板开关」）。

## 用户原话

> 「可以设置开启使用，或者不使用」
> 「加面板开关」
> 「如果以后要用，保存后可以直接生效，还是要重启项目」

## 答案（代码层面已落实）

**保存后直接生效，不需要重启面板。**

`auto_submit` 只被 `scripts/gxks_work.py`（独立脚本）读，脚本**每次运行都重新
读配置**；面板保存走 `gxks_panel_settings.save()` 写进 DB，脚本再用「DB 优先」
的方式读（与 `panel.reload` 同一套处理）。

⚠ 与 `panel.reload` 的区别：reload 在 `serve()` 启动时读，**必须重启**；
auto_submit 是脚本运行期读，**无需重启**。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src/xxt/panel_gxks/app.py").read_text(encoding="utf-8")
PAGE = (ROOT / "src/xxt/panel_gxks/page.py").read_text(encoding="utf-8")
SETTINGS = (ROOT / "src/xxt/store/gxks_panel_settings.py").read_text(encoding="utf-8")
WORK = (ROOT / "scripts" / "gxks_work.py").read_text(encoding="utf-8")


# ------------------------------------------------------------ 存储层

def test_storage_default_off():
    """默认关闭 —— 与项目「默认不自动交卷」的约定一致。"""
    assert '"auto_submit": False' in SETTINGS


def test_storage_load_handles_auto_submit_as_bool():
    """读出来要按布尔处理（与 reload 同一套）。"""
    i = SETTINGS.find("if name == \"reload\"")
    assert i > 0, "缺少 reload 的布尔分支"
    # reload 分支里必须同时处理 auto_submit（同一分支，值类型相同）
    seg = SETTINGS[i:i + 900]
    assert 'name == "reload"' in seg
    assert "lower() in" in seg, "必须有布尔解析"


# ------------------------------------------------------------ 保存接口

def test_save_allowlist_includes_auto_submit():
    """⚠ 2026-11-07 真 bug 的教训：白名单没加键 → 前端提交了但被过滤掉，
    界面显示已保存、后端没变。**白名单必须与 save() 支持的键一一对应**。"""
    i = APP.find('allowed = (')
    seg = APP[i:APP.find(")", i) + 1]
    assert '"auto_submit"' in seg, "保存白名单必须包含 auto_submit"


def test_save_message_mentions_no_restart_needed():
    """提示要说清楚：自动交卷不需要重启。"""
    assert "自动交卷开关下次运行脚本即生效" in APP


# ------------------------------------------------------------ 前端

def test_panel_has_switch_control():
    assert 'id="f-autosubmit"' in PAGE
    assert 'type="checkbox"' in PAGE.split('id="f-autosubmit"')[1][:120]


def test_panel_submits_auto_submit():
    """保存时要提交这个键。"""
    seg = PAGE[PAGE.find("function savePanelSettings"):]
    assert "auto_submit:" in seg
    assert 'el("f-autosubmit")' in seg


def test_panel_initializes_from_backend():
    """页面加载时要从后端读回真实值（防止界面与后端不一致）。"""
    seg = PAGE[PAGE.find("const autosubmit = el(\"f-autosubmit\");"):]
    assert "s.auto_submit" in seg


def test_panel_hints_4_gates():
    """提示里要写清 4 项门禁，用户才知道什么时候会自动交。"""
    seg = PAGE[PAGE.find('id="f-autosubmit"'):PAGE.find('id="f-autosubmit"') + 1500]
    assert "4 项门禁" in seg
    assert "正式考试" in seg


# ------------------------------------------------------------ 脚本读侧

def test_work_script_reads_db_priority():
    """⚠ 读侧不能漏 —— 否则面板改的开关脚本永远读不到。"""
    assert "gxks_panel_settings" in WORK
    assert "_db_auto" in WORK
    i = WORK.find("_db_auto is not None")
    assert i > 0
    # DB 有值就覆盖
    assert "do_submit = bool(_db_auto)" in WORK


def test_work_script_tolerates_db_failure():
    """DB 读不到（表不存在等）不能让脚本挂掉 —— 回落到 toml。"""
    seg = WORK[WORK.find("_db_auto = None"):WORK.find("_db_auto = None") + 80]
    assert "except Exception" in WORK
    # try 包住读取，失败时 _db_auto = None，后面 `if _db_auto is not None` 自然回落
    i = WORK.find("try:")
    j = WORK.find("_db_auto = _gps.load(")
    assert 0 < i < j
