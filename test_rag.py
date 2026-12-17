from rag import search_knowledge

for q in ["年假有几天", "报销超过多少钱要总监审批", "上班时间"]:
    print("问题：", q)
    print(search_knowledge(q))
    print("=" * 50)