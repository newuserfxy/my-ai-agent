import os
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool
from history import load_history, save_history

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
规则：
1. 涉及实时信息、新闻、你不确定的事实时，必须调用 web_search 搜索，不要凭空编造。
2. 回答要综合搜索结果，用中文简洁作答，并附上参考链接。
3. 需要计算时用 calculator，需要读写文件时用对应工具。
4. 多个工具可以连续调用，直到能给出最终答案。
5. 回答公司制度、产品文档等内部问题时，必须先调用 search_knowledge 查资料，
   依据查到的内容回答并注明出处；查不到就直说不知道，不要编造。
6. 同一个问题调用一次 search_knowledge 就够了，不要用相似关键词反复检索。"""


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