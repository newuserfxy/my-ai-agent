from rag_vector import embed_texts, cosine, _get_index

idx = _get_index()

for q in ["怎么请假", "出差回来多久内要报销", "几点上班"]:
    qv = embed_texts([q])[0]
    scores = [(cosine(qv, v), c) for v, c in zip(idx["vectors"], idx["chunks"])]
    scores.sort(key=lambda x: x[0], reverse=True)

    print("问题：", q)
    for s, c in scores:
        title = c["text"].splitlines()[0] if c["text"] else ""
        print(f"  {s:.3f}  {c['source']} | {title}")
    print("-" * 50)