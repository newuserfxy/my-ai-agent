import os
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool
from history import load_history, save_history

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
- 需要实时信息或计算时必须调用工具。
- 回答简洁，使用中文。"""

MAX_STEPS = 8


def to_dict(msg):
    """把模型的回复转成可 JSON 序列化的字典"""
    d = {"role": "assistant", "content": msg.content}
    if msg.tool_calls:
        d["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in msg.tool_calls
        ]
    return d


def run_agent(messages):
    for step in range(1, MAX_STEPS + 1):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS
        )
        msg = resp.choices[0].message
        messages.append(to_dict(msg))

        if not msg.tool_calls:
            return msg.content or "（无内容）", messages

        for tc in msg.tool_calls:
            result = run_tool(tc, confirm=True)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "已达到最大步数，停止。", messages


def main():
    messages = load_history()
    if messages:
        print(f"已加载 {len(messages)} 条历史消息（输入 /reset 可清空）。")
    else:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    print("AI Agent 已启动。exit 退出，/reset 清空历史。\n")

    while True:
        user_input = input("你：").strip()
        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            break
        if user_input == "/reset":
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            save_history(messages)
            print("已清空历史。\n")
            continue

        messages.append({"role": "user", "content": user_input})
        answer, messages = run_agent(messages)
        save_history(messages)          # ← 每轮存盘
        print(f"\nAI：{answer}\n")


if __name__ == "__main__":
    main()