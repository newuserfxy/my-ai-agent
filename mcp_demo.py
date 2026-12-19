"""最小 MCP 客户端演示：连上服务器 → 看工具清单 → 调一个工具"""

import sys

import anyio
from mcp import Client, StdioServerParameters
from mcp.types import TextContent


async def main():
    # 1) 告诉客户端“怎么启动这个 MCP 服务器”
    params = StdioServerParameters(
        command=sys.executable,            # 用当前虚拟环境的 Python（保证用对环境）
        args=["-m", "mcp_server_fetch"],   # 启动 mcp-server-fetch 这个服务器
    )

    # 2) 连上服务器（离开 with 块时自动断开）
    async with Client(params) as client:
        print("服务器信息:", client.server_info)
        print("协议版本:", client.protocol_version)

        # 3) 问它：你有哪些工具？
        listing = await client.list_tools()
        print(f"\n发现 {len(listing.tools)} 个工具：")
        for t in listing.tools:
            print(" -", t.name, "|", (t.description or "").splitlines()[0])
            print("   schema:", t.input_schema)

        # 4) 真调一次：抓一个网页
        result = await client.call_tool(
            "fetch",
            {"url": "https://api-docs.deepseek.com/zh-cn/guides/web_tools/"},
        )
        print("\nis_error:", result.is_error)
        for block in result.content:
            if isinstance(block, TextContent):
                print(block.text[:500])


if __name__ == "__main__":
    anyio.run(main)