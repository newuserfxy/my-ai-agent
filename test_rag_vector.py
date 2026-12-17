from rag import Index, load_chunks
from rag_vector import search_knowledge

kw_index = Index(load_chunks())   # 旧的关键词检索

questions = ["怎么请假", "出差回来多久内要报销", "几点上班"]

for q in questions:
    print("=" * 60)
    print("问题：", q)
    print("【向量检索】", search_knowledge(q).replace("\n", " ")[:90])
    hit = kw_index.search(q, top_k=1)[0]
    print("【关键词检索】", hit["text"].replace("\n", " ")[:90])