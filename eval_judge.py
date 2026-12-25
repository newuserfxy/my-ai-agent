"""让 AI 当评委：给 /ask 的回答打 1~5 分（LLM-as-judge）。"""

import json
import os

import requests
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

BASE = os.getenv("EVAL_BASE", "http://127.0.0.1:8000").rstrip("/")
TOKEN = os.getenv("SERVER_TOKEN")
HEADERS = {"x-api-key": TOKEN, "Content-Type": "application/json"}

client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

# 每道题：q=问题，ref=参考答案（你自己根据知识库写）
CASES = [
    {
        "q": "年假有几天？",
        "ref": "正式员工每年 10 天带薪年假；入职满一年后可休；需提前 3 个工作日在 OA 申请。",
    },
    {
        "q": "报销超过多少钱需要总监审批？",
        "ref": "单笔报销超过 5000 元需部门总监审批；出差结束后 7 天内提交发票。",
    },
    {
        "q": "婚假有几天？",
        "ref": "婚假 3 天。",
    },
]


def judge(question: str, ref: str, reply: str):
    prompt = (
        "你是评测员。请根据【参考答案】给【模型回答】打分（1~5 分）。\n"
        "5=完全正确且有用；3=部分正确；1=明显错误或答非所问。\n"
        '只输出一行 JSON：{"score": 数字, "reason": "一句话理由"}\n\n'
        f"【问题】{question}\n【参考答案】{ref}\n【模型回答】{reply[:1500]}"
    )
    r = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = (r.choices[0].message.content or "").strip()
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        d = json.loads(raw)
        return float(d.get("score", 0)), str(d.get("reason", ""))
    except Exception:
        return 0.0, "解析失败: " + raw[:120]


def main():
    scores = []
    for c in CASES:
        r = requests.post(f"{BASE}/ask", json={"message": c["q"]},
                          headers=HEADERS, timeout=120)
        data = r.json()
        reply = data.get("reply", "")
        sid = data.get("session_id")
        if sid:                                  # 评测建的会话顺手删掉
            try:
                requests.delete(f"{BASE}/ask/sessions/{sid}", headers=HEADERS, timeout=30)
            except Exception:
                pass

        s, reason = judge(c["q"], c["ref"], reply)
        scores.append(s)
        print(f"[{s:.0f}/5] {c['q']}")
        print(f"    理由: {reason}")

    avg = sum(scores) / len(scores)
    print(f"\n平均分: {avg:.2f} / 5")


if __name__ == "__main__":
    main()