import os

from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import (
    Agent, Runner, function_tool,
    set_default_openai_client, set_default_openai_api, set_tracing_disabled,
)

from tools import calculator, search_knowledge, web_search

load_dotenv()
set_tracing_disabled(True)
set_default_openai_client(AsyncOpenAI(
    api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL")
))
set_default_openai_api("chat_completions")
MODEL = os.getenv("MODEL", "deepseek-flash")


@function_tool
def docs(query: str) -> str:
    """检索公司内部知识库（制度、文档等）"""
    return search_knowledge(query)


@function_tool
def search(query: str) -> str:
    """联网搜索实时信息，返回带链接的结果"""
    return web_search(query)


@function_tool
def calc(expression: str) -> str:
    """计算数学表达式"""
    return calculator(expression)


docs_agent = Agent(
    name="docs_expert",
    handoff_description="负责公司内部制度、文档类问题（年假、报销、请假等）",
    instructions="你是公司制度问答专家，先用 docs 工具检索，再依据结果回答并注明出处。",
    model=MODEL,
    tools=[docs],
)

web_agent = Agent(
    name="web_expert",
    handoff_description="负责实时信息、新闻、网页类问题",
    instructions="你是联网信息专家，需要实时信息时用 search 工具，回答附链接。",
    model=MODEL,
    tools=[search],
)

calc_agent = Agent(
    name="calc_expert",
    handoff_description="负责数学计算",
    instructions="你是计算专家，必须用 calc 工具计算后再回答。",
    model=MODEL,
    tools=[calc],
)

triage = Agent(
    name="triage",
    instructions="你是接待员。判断问题类型：制度文档问题交给文档专家，"
                 "实时信息交给联网专家，需要计算交给计算专家；"
                 "其他问题自己回答。",
    model=MODEL,
    handoffs=[docs_agent, web_agent, calc_agent],
)


if __name__ == "__main__":
    for q in ["年假有几天？怎么申请？", "今天 AI 有什么新闻？", "88*12 等于多少？"]:
        result = Runner.run_sync(triage, q)
        print(f"问题：{q}")
        print(f"  最终由「{result.last_agent.name}」完成")
        print(f"  回答：{result.final_output}\n")