from multi_agent import route

questions = [
    "年假有几天？",
    "我的报销多久到账？",
    "今天 AI 有什么新闻？",
    "北京现在几点？",
    "帮我算 88*12",
    "帮我算一下 23*19+7",
    "你好，讲个笑话",
    "PDF 和 Word 有什么区别？",
    "帮我读一下 notes.txt",
    "把 hello world 写进 out.txt",
]

for q in questions:
    print(f"{route(q):8} ← {q}")