import os

from openai import OpenAI
from dotenv import load_dotenv

from tools import TOOL_SCHEMAS, run_tool

load_dotenv()

client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

# ---------- 1. 定义专家 ----------
SPECIALISTS = {
    "docs": {
        "desc": "公司内部制度、文档类问题（年假、报销、办公时间、请假、产品说明等）",
        "prompt": "你是公司制度问答专家。回答前必须先调用 search_knowledge 检索，"
                  "只依据检索结果作答并注明出处；查不到就说不知道，不要编造。",
        "tools": ["search_knowledge"],
    },
    "web": {
        "desc": "实时信息、新闻、网页内容、当前时间",
        "prompt": (
            "你是联网信息专家。\n"
            "1. 涉及实时信息时调用 web_search，max_results 填 3，一轮最多搜 1 次。\n"
            "2. 拿到结果后，挑最相关的 1~2 条作答并附链接；不要换关键词反复搜索。\n"
            "3. 如果结果不足以回答，就基于已有信息作答并说明局限，不要继续搜。\n"
            "4. 需要当前时间用 get_current_time。"
        ),
        "tools": ["web_search", "get_current_time"],
    },
    "calc": {
        "desc": "数学计算（算术、百分比、单位换算等）",
        "prompt": "你是计算专家。遇到计算必须调用 calculator，算完用中文简洁作答。",
        "tools": ["calculator"],
    },
    "general": {
        "desc": "其他一般性问题（闲聊、概念解释等）",
        "prompt": "你是一个友好简洁的中文助手。",
        "tools": [],
    },
    "file": {
        "desc": "读写本地文本文件（查看文件内容、把内容写入文件）",
        "prompt": (
            "你是文件管理专家。\n"
            "1. 读取文件用 read_file，写入文件用 write_file。\n"
            "2. 用户要求写文件时，先确认路径和内容再调用 write_file。\n"
            "3. 完成后简要汇报，使用中文。"
        ),
        "tools": ["read_file", "write_file"],
    },
}

DESCRIPTIONS = "\n".join(f"- {k}: {v['desc']}" for k, v in SPECIALISTS.items())


# ---------- 2. 接待员：只做分类 ----------
def route(question: str) -> str:
    resp = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content":
                "你是一个任务路由器。根据用户问题，从下面的专家里选一个最合适的，"
                "只回复专家编号，不要输出其他任何内容。\n\n" + DESCRIPTIONS},
            {"role": "user", "content": question},
        ],
    )
    raw = resp.choices[0].message.content
    # print(f"  [接待员原始回复] {raw!r}")

    choice = (raw or "").strip().strip(".。`\"' ").lower()
    # print(f"  [接待员解析结果] {choice!r}")

    if choice not in SPECIALISTS:          # 容错：回复里夹了别的字
        for k in SPECIALISTS:
            if k in choice:
                return k
        return "general"
    return choice


# ---------- 3. 专家自己走 Agent 循环 ----------
def schemas_for(tool_names):
    return [s for s in TOOL_SCHEMAS if s["function"]["name"] in tool_names]


def run_specialist(key: str, question: str) -> str:
    spec = SPECIALISTS[key]
    allowed = set(spec["tools"])
    schemas = schemas_for(allowed)

    messages = [
        {"role": "system", "content": spec["prompt"]},
        {"role": "user", "content": question},
    ]

    used = {}          # 记录每个工具被调了几次

    for _ in range(6):
        # 硬限制：web_search 已经调用 2 次，就不再提供工具，逼模型用已有信息回答
        schemas_now = [] if used.get("web_search", 0) >= 2 else schemas

        kwargs = {"model": MODEL, "messages": messages}
        if schemas_now:
            kwargs["tools"] = schemas_now
        resp = client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            return msg.content or "（无内容）"

        for tc in msg.tool_calls:
            used[tc.function.name] = used.get(tc.function.name, 0) + 1
            if tc.function.name not in allowed:
                result = f"工具 {tc.function.name} 不在你的可用范围内"
            else:
                result = run_tool(tc, confirm=True)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "已达到最大步数。"


def ask(question: str):
    key = route(question)
    print(f"[接待员] 交给 {key}：{SPECIALISTS[key]['desc']}")
    answer = run_specialist(key, question)
    print(f"\n[{key} 专家] {answer}\n")


if __name__ == "__main__":
    ask("年假有几天？怎么申请？")
    ask("今天 AI 领域有什么新闻？")
    ask("帮我算一下 (23+19)*3")
    ask("你好，介绍一下你自己")
    ask("帮我读一下 notes.txt")