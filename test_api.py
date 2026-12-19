import os

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "http://127.0.0.1:8000"
TOKEN = os.getenv("SERVER_TOKEN")
HEADERS = {"x-api-key": TOKEN}      # ← 新增：门禁卡

# 第一轮：不传 session_id，服务端自动建一个
r1 = requests.post(
    f"{BASE}/chat",
    json={"message": "我叫小明"},
    headers=HEADERS,
).json()
print("第一轮:", r1)

if "session_id" not in r1:           # ← 出错时先看清楚原因
    print("请求失败，返回：", r1)
    raise SystemExit
sid = r1["session_id"]

# 第二轮：带上 session_id
r2 = requests.post(
    f"{BASE}/chat",
    json={"message": "我叫什么？", "session_id": sid},
    headers=HEADERS,
).json()
print("第二轮:", r2)