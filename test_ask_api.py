import requests

BASE = "http://127.0.0.1:8000"

questions = [
    "年假有几天？",
    "帮我算 88*12",
    "今天 AI 有什么新闻？",
    "你好，讲个笑话",
    "帮我读一下 notes.txt",
]

for q in questions:
    r = requests.post(f"{BASE}/ask", json={"message": q}).json()
    print(f"Q: {q}")
    print(f"   专家: {r['agent']} — {r['agent_desc']}")
    print(f"   回答: {r['reply'][:80].replace(chr(10), ' ')}...")
    print("-" * 60)