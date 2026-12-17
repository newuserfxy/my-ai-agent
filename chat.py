import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-chat")

# 整个对话历史都存在这个列表里 —— 这就是"记忆"
messages = [{"role": "system", "content": "你是一个友好、简洁的中文助手。"}]

print("开始聊天，输入 exit 退出。\n")
while True:
    user_input = input("你：").strip()
    if user_input.lower() in ("exit", "quit"):
        break
    if not user_input:
        continue

    messages.append({"role": "user", "content": user_input})

    print("AI：", end="", flush=True)
    stream = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        stream=True,          # 开启流式：一个字一个字蹦出来
    )
    reply = ""
    for chunk in stream:
        delta = chunk.choices[0].delta.content or ""
        reply += delta
        print(delta, end="", flush=True)
    print()

    messages.append({"role": "assistant", "content": reply})