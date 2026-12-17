import os
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-chat")

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
规则：
1. 需要实时信息或计算时必须调用工具，不要凭记忆编造。
2. 回答简洁，使用中文。
3. 多个工具可以连续调用，直到你能给出最终答案。"""

MAX_STEPS = 8   # 防止无限循环


def run_agent(user_input: str) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input},
    ]

    for step in range(1, MAX_STEPS + 1):
        print(f"\n--- 第 {step} 步：请求模型 ---")
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS
        )
        msg = resp.choices[0].message
        messages.append(msg)

        # 模型不再调用工具 → 它给出了最终答案，结束
        if not msg.tool_calls:
            return msg.content or "（模型没有返回内容）"

        # 否则执行所有工具调用，进入下一轮
        for tc in msg.tool_calls:
            result = run_tool(tc)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "已达到最大步数，Agent 停止。"


if __name__ == "__main__":
    print(run_agent("查一下现在时间，算 17*23，然后告诉我北京天气，最后用一句话总结"))