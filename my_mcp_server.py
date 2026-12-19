"""我自己的 MCP 服务器：把 tools.py 里的函数发布成 MCP 工具"""

from mcp.server import MCPServer

from tools import calculator, get_current_time, get_weather, search_knowledge

mcp = MCPServer(
    "我的工具箱",
    instructions="提供数学计算、当前时间、城市天气和公司内部知识库检索。",
)


@mcp.tool()
def calc(expression: str) -> str:
    """计算数学表达式，例如 2+3*4 或 (10-2)/2。"""
    return calculator(expression)


@mcp.tool()
def current_time() -> str:
    """获取当前的日期和时间。"""
    return get_current_time()


@mcp.tool()
def weather(city: str) -> str:
    """查询某个城市的天气，例如 北京。"""
    return get_weather(city)


@mcp.tool()
def knowledge(query: str) -> str:
    """检索本地知识库文档，回答公司制度、产品说明等内部问题时使用。"""
    return search_knowledge(query)


if __name__ == "__main__":
    mcp.run()          # 默认用 stdio 模式（等客户端来连）