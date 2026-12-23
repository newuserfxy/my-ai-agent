"""精排 RAG：混合检索粗筛 → rerank 重排 → 取前 3。对外仍是 search_knowledge(query)。"""

import os
from collections import Counter

import requests
from dotenv import load_dotenv

from rag import Index, load_chunks, tokenize
from rag_vector import cosine, embed_texts, _get_index

load_dotenv()

RERANK_URL = os.getenv("RERANK_URL", "https://api.siliconflow.cn/v1/rerank")
RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
API_KEY = os.getenv("EMBED_API_KEY", "")

CANDIDATES = 8      # 粗筛取几个候选
TOP_K = 3           # rerank 后给模型几块

_kw_index = None


def _get_kw_index():
    global _kw_index
    if _kw_index is None:
        _kw_index = Index(load_chunks())
    return _kw_index


def reset_cache():
    """知识库变了之后调用（清掉关键词索引缓存）"""
    global _kw_index
    _kw_index = None


def _norm(xs):
    m = max(xs) if xs else 0.0
    return [x / m if m else 0.0 for x in xs]


def _candidates(query: str):
    """混合分（向量 0.6 + 关键词 0.4）粗筛出前 CANDIDATES 个块"""
    vec_idx = _get_index()
    if vec_idx is None:
        return []
    chunks = vec_idx["chunks"]

    qv = embed_texts([query])[0]
    vec = [cosine(qv, v) for v in vec_idx["vectors"]]

    kw_idx = _get_kw_index()
    qt = Counter(tokenize(query))
    kw = [kw_idx._score(d, qt) for d in kw_idx.docs]

    vn, kn = _norm(vec), _norm(kw)
    fused = [0.6 * vn[i] + 0.4 * kn[i] for i in range(len(chunks))]

    order = sorted(range(len(chunks)), key=lambda i: fused[i], reverse=True)[:CANDIDATES]
    return [chunks[i] for i in order]


def _rerank(query: str, texts):
    """调 rerank 接口；返回 [(原下标, 分数), ...] 按分数降序"""
    resp = requests.post(
        RERANK_URL,
        headers={"Authorization": f"Bearer {API_KEY}"},
        json={"model": RERANK_MODEL, "query": query,
              "documents": texts, "top_n": TOP_K},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("results") or data.get("data") or []

    out = []
    for r in items:
        idx = r.get("index")
        score = r.get("relevance_score", r.get("score", 0))
        if idx is not None:
            out.append((idx, score))
    out.sort(key=lambda x: x[1], reverse=True)
    return out[:TOP_K]


def search_knowledge(query: str) -> str:
    cands = _candidates(query)
    if not cands:
        return "知识库为空，请先在 knowledge/ 文件夹放入 .md 或 .txt 文件。"

    texts = [c["text"] for c in cands]
    try:
        ranked = _rerank(query, texts)
        picked = [cands[i] for i, _ in ranked]
    except Exception:
        picked = cands[:TOP_K]          # rerank 挂了就退回粗筛前 3（兜底）

    return "\n\n".join(f"【{c['source']}】\n{c['text']}" for c in picked)