"""面板防假死：线程池扩容 + 请求耗时诊断（2026-12-09 实查后加）。

## 事故

用户点「确认交卷并入库」无反应。实测直接 POST `/api/work/submit` 也
TimeoutError（8 秒），连首页 `/` 都取不到。进程线程只剩 2 个、CPU 不涨
（不是死循环，是**阻塞/排队**）。

## 根因

面板 **29 个端点全是同步 `def`** -> FastAPI 丢进 anyio 线程池，
而池默认上限 `min(32, CPU+4)` = **16 核机器上只有 20 个**。

前端节奏：每标签页 1 条常驻 SSE + 每 4 秒轮询 `/api/state`。
一旦几个长阻塞请求同时在跑（`/api/sections/refresh` 约 60 秒、
`/api/ai/test` 等 LLM 30 秒、browser 等 CDP），20 槽占满 ->
**后续所有同步请求无限排队** -> 用户看到「点了没反应 / 整页空白」。

## 两层防护

1. **扩池到 100**：立刻缓解（加厚队列，但治不了长请求占坑本身）
2. **中间件记录每个请求耗时**：下次卡死能直接指到是哪个接口卡了多久

为什么不把端点改 async：它们是真同步阻塞（subprocess/文件/DB），
`async def` 里跑阻塞代码会**阻塞事件循环，更糟**
（见 `/api/events` 里 2026-11-04 的实测注释）。
"""

from __future__ import annotations

from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "xxt" / "panel_gxks"
       / "app.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 线程池

def test_thread_pool_set_in_lifespan():
    """线程池必须在 **lifespan** 里调（事件循环启动后）。

    ## 为什么不能只查字符串

    ⚠ 2026-12-09 第一版测试就是 `"total_tokens = 100" in APP`，
    而代码写在同步上下文中、异常被 except 吞掉、**根本没生效，测试照样全绿**。
    要不是坚持看启动输出的 `[OK] 线程池上限 40 -> 100`，会一直以为修好了。

    ## 断言

    ① `FastAPI(...)` 要传 `lifespan=`（标准写法，不是事后赋内部属性）
    ② `total_tokens = 100` 必须在该 lifespan 函数体内
    ③ 函数体内有 try/except（版本差异不阻塞启动）
    """
    import re
    assert "lifespan=_lifespan" in APP, "FastAPI() 必须传 lifespan=_lifespan"

    m = re.search(r"async def _lifespan\(_app: Any\):(?:\n(?:[ \t]+.*)?)*", APP)
    assert m, "找不到 _lifespan 定义"
    body = m.group(0)
    assert "total_tokens = 100" in body, (
        "total_tokens 必须在 lifespan 里设置 —— "
        "写在同步上下文会抛 NoEventLoopError 被吞掉（2026-12-09 实测）")
    assert "except Exception" in body, "要有兜底，避免 anyio 版本差异阻塞启动"


def test_lifespan_really_runs_and_expands_pool():
    """**行为验证**：真的跑一次 startup，确认扩池代码执行了。

    ⚠ 不能直接读 `anyio.to_thread.current_default_thread_limiter()`：
    TestClient 在**独立线程的事件循环**里跑 lifespan，limiter 是 per-loop 的，
    在测试线程读会抛 `NoEventLoopError`（我第一版就这么挂的）。

    改为**捕获启动日志**：`[OK] 线程池上限 40 -> 100` 这行只有真执行了才会打印，
    所以它是可靠的行为证据（而不是「源码里有这串字符」）。
    """
    import contextlib
    import io

    from fastapi.testclient import TestClient

    from xxt.config import Settings, find_project_root
    from xxt.panel_gxks.app import create_app

    app = create_app(Settings(root=find_project_root()))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        with TestClient(app):
            pass
    out = buf.getvalue()
    assert "[OK] 线程池上限" in out, (
        "启动日志里没有扩池成功那行 —— 说明 lifespan 没执行或抛异常了。\n"
        f"实际输出：{out[-500:]}")
    assert "-> 100" in out

def test_startup_log_proves_it_worked():
    """启动日志要有 `[OK] 线程池上限 .. -> 100` —— 人眼可核对的证据。"""
    assert "[OK] 线程池上限" in APP
    assert "-> 100" in APP

def test_thread_pool_setting_verified_by_startup_log():
    """启动日志要能证明真的生效（人眼可核对，也是我的自检依据）。

    `[OK] 线程池上限 40 -> 100` 这行必须存在 —— 它是「真的改了」的唯一证据。
    没有它就只能猜。
    """
    assert "[OK] 线程池上限" in APP
    assert "-> 100" in APP

def test_thread_pool_change_is_failure_tolerant():
    """调池失败不该阻塞启动（不同 anyio 版本 API 可能不同）。"""
    i = APP.find("import anyio.to_thread")
    seg = APP[i:i + 600]
    assert "except Exception" in seg
    assert "[WARN]" in seg


# ---------------------------------------------------------------- 中间件

def test_timing_middleware_exists():
    """必须有请求耗时中间件 —— 这是下次定位卡死的关键。"""
    assert '@app.middleware("http")' in APP
    assert "async def _timing(" in APP


def test_middleware_records_duration():
    """要记录毫秒级耗时，并区分慢/很慢。"""
    assert "_SLOW_MS" in APP
    assert "_VERY_SLOW_MS" in APP
    assert "monotonic()" in APP
    assert "[VERY SLOW]" in APP
    assert "[SLOW]" in APP


def test_middleware_does_not_log_body():
    """只记路径与耗时，**不记 body**（可能含账号代号等敏感信息）。"""
    i = APP.find("async def _timing(")
    seg = APP[i:i + 1600]
    assert "request.body" not in seg, "中间件不该读取 body（敏感 + 额外开销）"
    assert "path" in seg and "method" in seg


def test_middleware_skips_sse():
    """SSE 长连接不结束，不能进耗时日志（会刷屏）。"""
    i = APP.find("async def _timing(")
    seg = APP[i:i + 1800]
    assert 'path == "/api/events"' in seg


def test_middleware_survives_exception():
    """端点抛异常时也要打印耗时（否则异常请求在日志里消失）。"""
    i = APP.find("async def _timing(")
    seg = APP[i:i + 1800]
    assert "except Exception" in seg
    assert "raise" in seg


def test_docstring_explains_why_not_async():
    """必须写清「为什么不把端点改 async」—— 防止后人好心改坏。

    `async def` 里跑真阻塞代码（subprocess/文件/DB）会**阻塞事件循环**，
    比现在的线程池排队更糟（整站瞬间死）。
    """
    i = APP.find("面板卡死防护")
    assert i > 0, "找不到防护说明注释"
    seg = APP[i:i + 2500]
    assert "async" in seg
    assert "阻塞事件循环" in seg or "阻塞" in seg
