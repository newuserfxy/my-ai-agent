import os

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "http://127.0.0.1:8000"
HEADERS = {"x-api-key": os.getenv("SERVER_TOKEN")}

# 第一轮：不传 session_id，服务端会新建一个
r1 = requests.post(f"{BASE}/ask", json={"message": "我叫小明"}, headers=HEADERS).json()
print("第一轮:", r1)
sid = r1["session_id"]

# 第二轮：带上同一个 session_id → 应该记得“小明”
r2 = requests.post(
    f"{BASE}/ask",
    json={"message": "我叫什么？", "session_id": sid},
    headers=HEADERS,
).json()
print("第二轮:", r2)

# 第三轮：不带 session_id → 全新会话，应该不知道
r3 = requests.post(f"{BASE}/ask", json={"message": "我叫什么？"}, headers=HEADERS).json()
print("第三轮（新会话）:", r3)