from collections import Counter

from rag import Index, load_chunks, tokenize
from rag_hybrid import search_knowledge
from rag_vector import cosine, embed_texts, _get_index


def show(q):
    vec_idx = _get_index()
    chunks = vec_idx["chunks"]

    qv = embed_texts([q])[0]
    vec = [cosine(qv, v) for v in vec_idx["vectors"]]

    kw_idx = Index(chunks)
    qt = Counter(tokenize(q))
    kw = [kw_idx._score(d, qt) for d in kw_idx.docs]

    def norm(xs):
        m = max(xs) or 1
        return [x / m for x in xs]

    vn, kn = norm(vec), norm(kw)
    fused = [0.6 * vn[i] + 0.4 * kn[i] for i in range(len(chunks))]

    def top1(scores):
        i = max(range(len(scores)), key=lambda i: scores[i])
        return chunks[i]["text"].splitlines()[0][:24]

    print("问题:", q)
    print("  向量 top1  :", top1(vec))
    print("  关键词 top1:", top1(kw))
    print("  混合 top1  :", top1(fused))
    print("  混合结果  :", search_knowledge(q).replace("\n", " ")[:80])
    print("-" * 60)


for q in ["怎么请假", "出差回来多久内要报销", "几点上班", "结婚能休几天", "年假有几天"]:
    show(q)