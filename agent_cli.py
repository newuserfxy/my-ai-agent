import os
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-chat")

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
- 需要实时信息或计算时必须调用工具。
- 回答简洁，使用中文。
- 多个工具可连续调用，直到能给出最终答案。"""

MAX_STEPS = 8


def run_agent(messages):
    """在当前 messages 上继续循环，返回 (最终回答, 更新后的 messages)"""
    for step in range(1, MAX_STEPS + 1):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS
        )
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            return msg.content or "（无内容）", messages

        for tc in msg.tool_calls:
            # confirm=True：危险工具（写文件）会先问你
            result = run_tool(tc, confirm=True)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "已达到最大步数，停止。", messages


def main():
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    print("AI Agent 已启动。输入 exit 退出，输入 /clear 清空历史。\n")

    while True:
        user_input = input("你：").strip()
        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            break
        if user_input == "/clear":
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            print("已清空历史。\n")
            continue

        messages.append({"role": "user", "content": user_input})
        answer, messages = run_agent(messages)
        print(f"\nAI：{answer}\n")


if __name__ == "__main__":
    main()