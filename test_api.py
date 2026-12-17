import requests

BASE = "http://127.0.0.1:8000"

# 第一轮：不传 session_id，服务端会自动建一个
r1 = requests.post(f"{BASE}/chat", json={"message": "我叫小明"}).json()
print("第一轮:", r1)
sid = r1["session_id"]

# 第二轮：带上 session_id，它就记得上一轮
r2 = requests.post(f"{BASE}/chat", json={
    "message": "我叫什么？",
    "session_id": sid,
}).json()
print("第二轮:", r2)