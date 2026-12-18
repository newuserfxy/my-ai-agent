from multi_agent import route

questions = [
    "年假有几天？",
    "今天 AI 有什么新闻？",
    "帮我算 88*12",
    "你好，讲个笑话",
    "我的报销多久到账",
    "北京天气怎么样",
]

for q in questions:
    print(f"{q}  →  {route(q)}")