import json
import os
import sys

import anyio
from dotenv import load_dotenv
from openai import AsyncOpenAI
from mcp import Client, StdioServerParameters
from mcp.types import TextContent

load_dotenv()

llm = AsyncOpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
需要时请调用工具，回答简洁，使用中文。"""

MAX_STEPS = 8


def mcp_tools_to_openai(tools):
    """把 MCP 的工具定义翻译成 OpenAI 能看懂的 tools 格式（= 万能转接头）"""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.input_schema,
            },
        }
        for t in tools
    ]


def blocks_to_text(content):
    """把 MCP 返回的内容块里的文字拼出来"""
    parts = []
    for b in content:
        if isinstance(b, TextContent):
            parts.append(b.text)
    return "\n".join(parts) or "（工具没有返回文本内容）"


def to_dict(msg):
    """把模型回复转成可存的历史（字典）"""
    d = {"role": "assistant", "content": msg.content}
    if msg.tool_calls:
        d["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
            }
            for tc in msg.tool_calls
        ]
    return d


async def run_agent(mcp_client, user_input: str) -> str:
    # ① 向 MCP 服务器要工具清单，再翻译成模型认识的格式
    listing = await mcp_client.list_tools()
    openai_tools = mcp_tools_to_openai(listing.tools)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input},
    ]

    for step in range(1, MAX_STEPS + 1):
        print(f"\n--- 第 {step} 步：请求模型 ---")
        resp = await llm.chat.completions.create(
            model=MODEL, messages=messages, tools=openai_tools
        )
        msg = resp.choices[0].message
        messages.append(to_dict(msg))

        # 模型没要工具 → 它给出最终答案，结束
        if not msg.tool_calls:
            return msg.content or "（无内容）"

        # 模型要调工具 → 转给 MCP 服务器执行，把结果塞回对话
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            print(f"  [调用 MCP 工具] {name}({args})")
            try:
                result = await mcp_client.call_tool(name, args)
                text = blocks_to_text(result.content)
                if result.is_error:
                    text = "工具返回错误：" + text
            except Exception as e:
                text = f"调用失败：{type(e).__name__}: {e}"
            print(f"  [工具返回] {text[:300]}")

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": text[:12000],      # 截太长会撑爆上下文
            })

    return "已达到最大步数，停止。"


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=["my_mcp_server.py"],       # 原来是 ["-m", "mcp_server_fetch"]
    )
    async with Client(params) as mcp_client:
        answer = await run_agent(
            mcp_client,
            "算一下 17*23 等于多少，再看看北京天气，顺便查一下年假有几天。",
        )
        print("\n最终回答：", answer)


if __name__ == "__main__":
    anyio.run(main)