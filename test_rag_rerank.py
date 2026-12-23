from rag_hybrid import search_knowledge as hybrid
from rag_rerank import search_knowledge as reranked

for q in ["怎么请假", "几点上班", "出差回来多久内要报销", "结婚能休几天"]:
    print("问题:", q)
    print("  混合 :", hybrid(q).replace("\n", " ")[:70])
    print("  精排 :", reranked(q).replace("\n", " ")[:70])
    print("-" * 50)