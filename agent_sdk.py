import os
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import (
    Agent, Runner, function_tool,
    set_default_openai_client, set_default_openai_api,
    set_tracing_disabled,
)

load_dotenv()

# 关掉向 OpenAI 上报的 tracing（可选）
set_tracing_disabled(True)

# 让 Agents SDK 走 DeepSeek 的兼容接口
set_default_openai_client(AsyncOpenAI(
    api_key=os.getenv("API_KEY"),
    base_url=os.getenv("BASE_URL"),
))
set_default_openai_api("chat_completions")

MODEL = os.getenv("MODEL", "deepseek-flash")


@function_tool
def get_weather(city: str) -> str:
    """查询某个城市的天气。"""
    fake = {"北京": "晴 12℃", "上海": "多云 18℃", "深圳": "小雨 24℃"}
    return fake.get(city, f"没有找到 {city} 的天气数据")


@function_tool
def calculator(expression: str) -> str:
    """计算一个数学表达式，例如 2+3*4。"""
    allowed = set("0123456789+-*/(). %")
    if not set(expression) <= allowed:
        return "错误：表达式含不允许的字符"
    try:
        return str(eval(expression, {"__builtins__": {}}, {}))
    except Exception as e:
        return f"计算失败：{e}"


agent = Agent(
    name="小助手",
    instructions="你是一个可以调用工具的助手，回答简洁，使用中文。",
    model=MODEL,
    tools=[get_weather, calculator],
)


if __name__ == "__main__":
    result = Runner.run_sync(agent, "北京天气怎么样？另外 88*12 等于多少？")
    print(result.final_output)