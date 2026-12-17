import os
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-chat")

messages = [
    {"role": "user", "content": "现在几点？帮我算一下 (23+19)*3，再看看深圳天气"}
]

# 第一次请求：模型看到工具清单，决定调用哪些工具
resp = client.chat.completions.create(
    model=MODEL, messages=messages, tools=TOOL_SCHEMAS
)
msg = resp.choices[0].message

if not msg.tool_calls:
    print("模型没有调用工具：", msg.content)
else:
    # 必须把模型的这条消息原样加回历史
    messages.append(msg)

    # 执行每个工具调用，并把结果以 role=tool 加回去
    for tc in msg.tool_calls:
        result = run_tool(tc)
        messages.append({
            "role": "tool",
            "tool_call_id": tc.id,   # 必须对上，模型靠它认领结果
            "content": result,
        })

    # 第二次请求：模型拿到工具结果，生成最终回答
    resp2 = client.chat.completions.create(
        model=MODEL, messages=messages, tools=TOOL_SCHEMAS
    )
    print("\n最终回答：", resp2.choices[0].message.content)