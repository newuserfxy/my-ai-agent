import math
import os
import re
from collections import Counter

DOC_DIR = "knowledge"
CHUNK_SIZE = 300  # 每块约 300 字


def tokenize(text: str):
    """中文按相邻两字切（bigram），英文数字按整词"""
    text = text.lower()
    tokens = []
    for word in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text):
        if re.match(r"[a-z0-9]", word):
            tokens.append(word)
        elif len(word) == 1:
            tokens.append(word)
        else:
            tokens += [word[i:i + 2] for i in range(len(word) - 1)]
    return tokens


def split_text(text: str):
    """按空行切成自然段；太长的段再按 CHUNK_SIZE 硬切；太短的（如大标题）跳过"""
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    for p in parts:
        if len(p) < 20:          # 像 "# 星辰科技员工手册" 这种标题跳过
            continue
        if len(p) <= CHUNK_SIZE:
            chunks.append(p)
        else:
            for i in range(0, len(p), CHUNK_SIZE):
                piece = p[i:i + CHUNK_SIZE].strip()
                if piece:
                    chunks.append(piece)
    return chunks


def load_chunks():
    chunks = []
    if not os.path.isdir(DOC_DIR):
        return chunks
    for name in sorted(os.listdir(DOC_DIR)):
        if name.endswith((".md", ".txt")):
            path = os.path.join(DOC_DIR, name)
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
            for piece in split_text(text):
                chunks.append({"source": name, "text": piece})
    return chunks


class Index:
    def __init__(self, chunks):
        self.chunks = chunks
        self.docs = [Counter(tokenize(c["text"])) for c in chunks]
        n_docs = len(chunks)
        df = Counter()
        for d in self.docs:
            for t in d:
                df[t] += 1
        # IDF：越罕见的词权重越高
        self.idf = {t: math.log((n_docs + 1) / (n + 1)) + 1 for t, n in df.items()}

    def _score(self, doc, query_tokens):
        s = 0.0
        for t, qc in query_tokens.items():
            if t in doc:
                s += qc * doc[t] * self.idf.get(t, 0.0)
        if doc:
            s /= math.sqrt(sum(v * v for v in doc.values()))
        return s

    def search(self, query: str, top_k: int = 3):
        q = Counter(tokenize(query))
        ranked = sorted(
            range(len(self.docs)),
            key=lambda i: self._score(self.docs[i], q),
            reverse=True,
        )
        return [self.chunks[i] for i in ranked[:top_k]]


_index = None


def search_knowledge(query: str) -> str:
    """检索本地知识库，返回最相关的几段内容"""
    global _index
    if _index is None:
        chunks = load_chunks()
        if not chunks:
            return "知识库为空，请先在 knowledge/ 文件夹放入 .md 或 .txt 文件。"
        _index = Index(chunks)

    hits = _index.search(query, top_k=3)
    if not hits:
        return "没有找到相关内容。"
    return "\n\n".join(f"【{h['source']}】\n{h['text']}" for h in hits)