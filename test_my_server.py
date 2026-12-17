import sys

import anyio
from mcp import Client, StdioServerParameters
from mcp.types import TextContent


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=["my_mcp_server.py"],      # ← 启动我们自己写的服务器
    )

    async with Client(params) as client:
        print("服务器:", client.server_info)
        print("说明:", client.instructions)

        listing = await client.list_tools()
        print(f"\n发现 {len(listing.tools)} 个工具：")
        for t in listing.tools:
            print(" -", t.name, "|", (t.description or "").splitlines()[0])

        result = await client.call_tool("calc", {"expression": "17*23"})
        print("\nis_error:", result.is_error)
        for block in result.content:
            if isinstance(block, TextContent):
                print(block.text)

        result = await client.call_tool("knowledge", {"query": "年假有几天"})
        print("\n知识库返回：")
        for block in result.content:
            if isinstance(block, TextContent):
                print(block.text[:300])


if __name__ == "__main__":
    anyio.run(main)