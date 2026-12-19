import os

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "http://127.0.0.1:8000"
HEADERS = {"x-api-key": os.getenv("SERVER_TOKEN")}

questions = [
    "年假有几天？",
    "帮我算 88*12",
    "今天 AI 有什么新闻？",
    "你好，讲个笑话",
]

for q in questions:
    r = requests.post(f"{BASE}/ask", json={"message": q}, headers=HEADERS)
    if r.status_code != 200:
        print(q, "→", r.status_code, r.json())
        continue
    d = r.json()
    print(f"Q: {q}")
    print(f"   专家: {d['agent']} — {d['agent_desc']}")
    print(f"   回答: {d['reply'][:80].replace(chr(10), ' ')}...")
    print("-" * 50)