"""
混合检索：向量（看意思）+ 关键词（看字面）各打一个分，加权合并。
对外仍是 search_knowledge(query) -> str（接口不变）。
"""

from collections import Counter

from rag import Index, load_chunks, tokenize
from rag_vector import cosine, embed_texts, _get_index

VEC_WEIGHT = 0.6      # 语义（向量）分的权重
KW_WEIGHT = 0.4       # 关键词分权重
TOP_K = 3

_kw_index = None


def _get_kw_index():
    global _kw_index
    if _kw_index is None:
        _kw_index = Index(load_chunks())
    return _kw_index


def _norm(scores):
    """把一组分数归一化到 0~1（除以最大值）"""
    m = max(scores) if scores else 0.0
    return [s / m if m > 0 else 0.0 for s in scores]


def search_knowledge(query: str) -> str:
    vec_idx = _get_index()
    if vec_idx is None:
        return "知识库为空，请先在 knowledge/ 文件夹放入 .md 或 .txt 文件。"

    chunks = vec_idx["chunks"]
    vectors = vec_idx["vectors"]

    # ① 向量分：问题向量 vs 每块向量
    qv = embed_texts([query])[0]
    vec_scores = [cosine(qv, v) for v in vectors]

    # ② 关键词分：TF-IDF
    kw_idx = _get_kw_index()
    q_tokens = Counter(tokenize(query))
    kw_scores = [kw_idx._score(doc, q_tokens) for doc in kw_idx.docs]

    # ③ 各自归一化 → 加权
    vn = _norm(vec_scores)
    kn = _norm(kw_scores)
    fused = [VEC_WEIGHT * vn[i] + KW_WEIGHT * kn[i] for i in range(len(chunks))]

    # ④ 按总分排，取前 3
    order = sorted(range(len(chunks)), key=lambda i: fused[i], reverse=True)
    parts = []
    for i in order[:TOP_K]:
        c = chunks[i]
        parts.append(f"【{c['source']}】\n{c['text']}")
    return "\n\n".join(parts)

def reset_cache():
    global _kw_index
    _kw_index = None