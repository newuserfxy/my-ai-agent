import re

from tools import calculator, get_current_time


def test_calculator_basic():
    assert calculator("2+3*4") == "14"
    assert calculator("(10-2)/2") == "4.0"


def test_calculator_rejects_bad_chars():
    # 带奇怪字符的表达式应当被拒绝
    out = calculator("__import__('os').system('ls')")
    assert "错误" in out


def test_get_current_time_format():
    t = get_current_time()
    assert re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", t)