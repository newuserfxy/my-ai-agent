from rag import load_chunks, Index

idx = Index(load_chunks())
for q in ["年假有几天", "报销超过多少钱要总监审批", "上班时间"]:
    hit = idx.search(q, top_k=1)[0]
    print("问题：", q)
    print(hit["text"])
    print("=" * 40)