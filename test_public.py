import os

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "https://8.138.116.181.sslip.io"
TOKEN = os.getenv("SERVER_TOKEN")

# 1) 带 key 调 /ask
r = requests.post(
    f"{BASE}/ask",
    json={"message": "年假有几天？"},
    headers={"x-api-key": TOKEN},
)
print("带 key:", r.status_code, r.json())

# 2) 不带 key → 401
r2 = requests.post(f"{BASE}/ask", json={"message": "你好"})
print("不带 key:", r2.status_code, r2.json())

# 3) 查健康
print("health:", requests.get(f"{BASE}/health").json())