import os
import requests
from dotenv import load_dotenv

load_dotenv()
BASE = "http://127.0.0.1:8000"
TOKEN = os.getenv("SERVER_TOKEN")

# 1) 不带 key → 应该 401
r = requests.post(f"{BASE}/ask", json={"message": "年假有几天？"})
print("不带 key:", r.status_code, r.json())

# 2) 带 key → 应该 200
r = requests.post(
    f"{BASE}/ask",
    json={"message": "年假有几天？"},
    headers={"x-api-key": TOKEN},
)
print("带 key:", r.status_code, r.json().get("agent"))

# 3) 连续发很多次 → 会出现 429
codes = []
for _ in range(25):
    codes.append(requests.post(
        f"{BASE}/ask", json={"message": "你好"},
        headers={"x-api-key": TOKEN},
    ).status_code)
print("连续 25 次状态码:", codes)