"""选项文本匹配必须归一化（2026-12-08 用户实拍）。

## 事故

练习 15265（3.4 当代中国军事思想）第 2 题：
    [FAIL] 模型答案无法映射到选项：十个坚持
整卷停止（3 题一题没做）。

查浏览器发现**选项 B 就是「十个坚持」**，只是平台原文带中文引号：

    A、“一个总体”
    B、“十个坚持”     <- 平台
    C、“十一个明确”
    D、“四个意识”

AI 答「十个坚持」（没带引号）→ 精确匹配失败 → 抛错 → 整卷停。

## 修法

匹配前归一化：全角转半角、去引号/书名号/空白、去首尾标点。
**只用于比较**，不改变写进平台的实际 value。

## 歧义必须拒绝

归一化后若有多个选项相同（如「A」和「“A”」），**不能猜**——猜错比不填更糟。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pytest  # noqa: E402

from xxt.adapters.gxks.work import (  # noqa: E402
    WorkError, _match_option, _norm_option, keys_from_answer)

#: 练习 15265 第 2 题的真实选项（平台原文带中文引号）
_REAL_OPTS = ["“一个总体”", "“十个坚持”", "“十一个明确”", "“四个意识”"]


def test_norm_strips_chinese_quotes():
    assert _norm_option("“十个坚持”") == "十个坚持"


def test_norm_strips_english_quotes():
    assert _norm_option('"十个坚持"') == "十个坚持"
    assert _norm_option("'十个坚持'") == "十个坚持"


def test_norm_handles_fullwidth():
    """全角字母数字转半角。"""
    assert _norm_option("ＡＢＣ１２３") == "ABC123"


def test_norm_strips_whitespace_and_tail_punct():
    assert _norm_option("  十个坚持  ") == "十个坚持"
    assert _norm_option("十个坚持。") == "十个坚持"
    assert _norm_option("十个坚持，") == "十个坚持"


def test_real_case_now_matches():
    """回归：练习 15265 那次失败的答案现在要能映射。"""
    assert keys_from_answer(["十个坚持"], _REAL_OPTS) == ["b"]


def test_quoted_answer_still_matches():
    assert keys_from_answer(["“十个坚持”"], _REAL_OPTS) == ["b"]


def test_other_options_not_confused():
    """别把「十一个明确」错配成「十个坚持」。"""
    assert keys_from_answer(["十一个明确"], _REAL_OPTS) == ["c"]
    assert keys_from_answer(["四个意识"], _REAL_OPTS) == ["d"]


def test_letter_still_works():
    assert keys_from_answer(["B"], _REAL_OPTS) == ["b"]


def test_letter_plus_text_works():
    assert keys_from_answer(["B、“十个坚持”"], _REAL_OPTS) == ["b"]


def test_ambiguity_is_rejected():
    """归一化后多个选项相同 -> 必须拒绝，不许猜。

    ⚠ 这是归一化本身带来的风险：`“坚持”` 和 `坚持` 归一化后都是 `坚持`。
    猜测等于把 50% 概率的错答写进平台，比不填更糟。

    ⚠ 注意测试构造：**不能用「A」当答案** —— 单个字母会走 `letter_only`
    分支（AI 明确说选 A，这是合法输入），根本到不了文本匹配。
    必须用**文字**答案才能触发歧义检测。
    """
    opts = ["“坚持”", "坚持", "奋斗"]
    norm = [_norm_option(o) for o in opts]
    assert norm[0] == norm[1] == "坚持"       # 确认构造出了歧义
    assert _match_option("坚持", norm) == -1   # 多义
    with pytest.raises(WorkError, match="多个选项"):
        keys_from_answer(["坚持"], opts)


def test_single_letter_is_letter_choice_not_ambiguity():
    """单个字母是「明确选了第几个」，不走文本匹配，也不该被判歧义。"""
    opts = ["“A”", "A", "B"]
    assert keys_from_answer(["A"], opts) == ["a"]


def test_no_match_still_raises():
    """真找不到才抛错（不能因为加了归一化就放过所有东西）。"""
    with pytest.raises(WorkError, match="无法映射"):
        keys_from_answer(["完全不存在的答案"], _REAL_OPTS)


def test_matching_does_not_change_written_value():
    """归一化只用于比较 —— 返回的仍是字母 key，不是归一化后的文本。"""
    got = keys_from_answer(["十个坚持"], _REAL_OPTS)
    assert got == ["b"]
    assert all(k in "abcd" for k in got)
