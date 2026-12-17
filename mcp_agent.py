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
你可以使用 MCP 工具（例如抓取网页）。
需要时请调用工具，回答简洁，使用中文。
抓取网页时用一次 fetch 就够了（max_length 用 6000 左右）；
如果抓到的内容已经能回答问题，就直接作答，不要为了读完整篇反复翻页。"""

MAX_STEPS = 8


def mcp_tools_to_openai(tools):
    """把 MCP 的工具定义翻译成 OpenAI 的 tools 格式 —— 这一步就是 MCP 的「通用适配器」"""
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
    parts = []
    for b in content:
        if isinstance(b, TextContent):
            parts.append(b.text)
    return "\n".join(parts) or "（工具没有返回文本内容）"


def to_dict(msg):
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

        if not msg.tool_calls:
            return msg.content or "（无内容）"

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
                "content": text[:12000],   # 截断一下，别把上下文撑爆
            })

    return "已达到最大步数，停止。"


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server_time"],
    )
    async with Client(params) as mcp_client:
        answer = await run_agent(
            mcp_client,
            "现在上海几点？东京现在几点？",
        )
        print("\n最终回答：", answer)


if __name__ == "__main__":
    anyio.run(main)