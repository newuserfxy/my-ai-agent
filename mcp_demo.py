import sys

import anyio
from mcp import Client, StdioServerParameters
from mcp.types import TextContent


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server_time"],      # ← 时间服务器
    )

    async with Client(params) as client:
        print("服务器信息:", client.server_info)
        print("协议版本:", client.protocol_version)

        listing = await client.list_tools()
        print(f"\n发现 {len(listing.tools)} 个工具：")
        for t in listing.tools:
            first_line = (t.description or "").splitlines()[0] if t.description else ""
            print(" -", t.name, "|", first_line)
            print("   schema:", t.input_schema)

        # 调时间服务器自己的工具（不是 fetch）
        result = await client.call_tool(
            "get_current_time",
            {"timezone": "Asia/Shanghai"},
        )
        print("\nis_error:", result.is_error)
        for block in result.content:
            if isinstance(block, TextContent):
                print(block.text)


if __name__ == "__main__":
    anyio.run(main)