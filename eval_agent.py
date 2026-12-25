"""简单评测：固定几道题，检查回答里有没有“必须出现的关键词”。"""

import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = os.getenv("EVAL_BASE", "http://127.0.0.1:8000").rstrip("/")
TOKEN = os.getenv("SERVER_TOKEN")
HEADERS = {"x-api-key": TOKEN, "Content-Type": "application/json"}

CASES = [
    {"q": "年假有几天？",               "must": ["10"]},
    {"q": "报销超过多少钱需要总监审批？", "must": ["5000"]},
    {"q": "帮我算 88*12",               "must": ["1056"]},
    {"q": "婚假有几天？",               "must": ["3"]},
    {"q": "几点上班？",                 "must": ["10:00"]},
    {"q": "差旅住宿标准是多少？",        "must": ["400"]},
]


def run_case(c):
    t0 = time.time()
    try:
        r = requests.post(f"{BASE}/ask",
                          json={"message": c["q"]},
                          headers=HEADERS, timeout=120)
        data = r.json()
        reply = data.get("reply", "")
        sid = data.get("session_id")
        # 评测建的会话顺手删掉，别把会话列表弄乱
        if sid:
            try:
                requests.delete(f"{BASE}/ask/sessions/{sid}", headers=HEADERS, timeout=30)
            except Exception:
                pass
    except Exception as e:
        return False, f"请求失败: {e}", time.time() - t0

    ok = all(k in reply for k in c["must"])
    return ok, reply, time.time() - t0


def main():
    passed = 0
    for c in CASES:
        ok, reply, sec = run_case(c)
        print(f"[{'PASS' if ok else 'FAIL'}] {c['q']}  ({sec:.1f}s)")
        if not ok:
            print("   回复:", str(reply).replace("\n", " ")[:200])
        else:
            passed += 1

    total = len(CASES)
    print(f"\n通过率: {passed}/{total}")
    sys.exit(0 if passed == total else 1)      # 有 FAIL 就返回非 0（方便以后接 CI）


if __name__ == "__main__":
    main()