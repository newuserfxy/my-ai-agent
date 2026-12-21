from multi_agent import SPECIALISTS
from rag_vector import cosine
from tools import TOOL_SCHEMAS


def test_specialists_use_known_tools():
    """每个专家配置的 tools，都必须在 TOOL_SCHEMAS 里存在"""
    names = {s["function"]["name"] for s in TOOL_SCHEMAS}
    for key, spec in SPECIALISTS.items():
        for t in spec["tools"]:
            assert t in names, f"专家 {key} 用了不存在的工具 {t}"


def test_every_specialist_has_desc_and_prompt():
    for key, spec in SPECIALISTS.items():
        assert spec["desc"].strip(), f"{key} 缺少 desc"
        assert spec["prompt"].strip(), f"{key} 缺少 prompt"


def test_cosine_basics():
    assert abs(cosine([1, 0], [1, 0]) - 1.0) < 1e-6      # 完全同向
    assert abs(cosine([1, 0], [0, 1])) < 1e-6            # 垂直 → 0