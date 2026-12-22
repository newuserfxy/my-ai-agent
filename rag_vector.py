import hashlib
import json
import math
import os

import requests
from dotenv import load_dotenv

from rag import load_chunks   # 复用之前的“按段落切块”

load_dotenv()

EMBED_BASE_URL = os.getenv("EMBED_BASE_URL", "https://api.siliconflow.cn/v1")
EMBED_API_KEY = os.getenv("EMBED_API_KEY", "")
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-m3")

CACHE_FILE = "vector_index.json"   # 向量索引缓存文件


def embed_texts(texts: list[str]) -> list[list[float]]:
    """调用 embedding 接口，把一批文本变成向量"""
    resp = requests.post(
        f"{EMBED_BASE_URL}/embeddings",
        headers={"Authorization": f"Bearer {EMBED_API_KEY}"},
        json={"model": EMBED_MODEL, "input": texts},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()["data"]
    data.sort(key=lambda d: d["index"])   # 保证顺序与输入一致
    return [d["embedding"] for d in data]


def cosine(a: list[float], b: list[float]) -> float:
    """余弦相似度：1 表示完全同向（最相似），0 表示无关"""
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _signature(chunks) -> str:
    """知识库内容的指纹；内容变了指纹就变，缓存自动失效"""
    raw = "\n".join(c["text"] for c in chunks)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


_index_cache = None


def _get_index():
    """构建/读取向量索引（缓存到文件，避免每次运行都重新 embedding）"""
    global _index_cache
    if _index_cache is not None:
        return _index_cache

    chunks = load_chunks()
    if not chunks:
        return None

    sig = _signature(chunks)

    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if cached.get("signature") == sig and len(cached.get("vectors", [])) == len(chunks):
                _index_cache = {"chunks": chunks, "vectors": cached["vectors"]}
                return _index_cache
        except Exception:
            pass

    # 重新 embedding 并写入缓存
    vectors = embed_texts([c["text"] for c in chunks])
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump({"signature": sig, "vectors": vectors}, f)
    _index_cache = {"chunks": chunks, "vectors": vectors}
    return _index_cache


def search_knowledge(query: str) -> str:
    """向量检索：按语义返回最相关的 3 段（接口和原来完全一样）"""
    idx = _get_index()
    if idx is None:
        return "知识库为空，请先在 knowledge/ 文件夹放入 .md 或 .txt 文件。"

    qv = embed_texts([query])[0]
    scored = [(cosine(qv, vec), i) for i, vec in enumerate(idx["vectors"])]
    scored.sort(reverse=True)

    parts = []
    for score, i in scored[:3]:
        c = idx["chunks"][i]
        parts.append(f"【{c['source']}】\n{c['text']}")
    return "\n\n".join(parts)

def reset_cache():
    """知识库变了之后调用，让下一次检索重建索引"""
    global _index_cache
    _index_cache = None