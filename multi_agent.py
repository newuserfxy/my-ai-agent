import os
import json
from openai import OpenAI
from dotenv import load_dotenv

from tools import TOOL_SCHEMAS, run_tool, TOOLS

load_dotenv()

client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

# ---------- 1. 定义专家 ----------
SPECIALISTS = {
    "docs": {
        "desc": "公司内部制度、文档类问题（年假、报销、办公时间、请假、产品说明等）",
        "prompt": "你是公司制度问答专家。回答前必须先调用 search_knowledge 检索，"
                  "只依据检索结果作答并注明出处；查不到就说不知道，不要编造。"
                  "每次都重新调用 search_knowledge 检索；不要沿用上文里“没找到/答案没变”的旧结论，以本次检索结果为准。"
                  "如果用户提到以前聊过的内容，可用 search_history 搜索历史对话。",
        "tools": ["search_knowledge", "search_history"],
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
        "prompt": "你是一个友好简洁的中文助手。用户说“记住…”时调用 remember；问“你记得我什么”时调用 recall；说“忘掉…”时调用 forget；要求翻译时调用 translate；问以前聊过什么时调用 search_history。",
        "tools": ["remember", "translate", "recall", "forget", "search_history"],
    },
    "web": {
        "desc": "实时信息、新闻、网页内容、当前时间",
        "prompt": (
            "你是联网信息专家。\n"
            "1. 涉及实时信息时调用 web_search，max_results 填 3，一轮最多搜 1 次。\n"
            "2. 用户给了网址要求总结/分析时，用 fetch_url 抓取网页内容后再回答。\n"
            "3. 拿到结果后，挑最相关的 1~2 条作答并附链接；不要换关键词反复搜索。\n"
            "4. 结果不足以回答，就基于已有信息作答并说明局限。\n"
            "5. 需要当前时间用 get_current_time。\n"
            "6. fetch_url 默认取前 5000 字；若已有内容能回答问题就直接作答，不要反复用 start_index 翻页。"
            "7. 若前 5000 字已能回答，就直接总结，不要反复翻页。"
        ),
        "tools": ["web_search", "get_current_time", "fetch_url"],   # ← 加 fetch_url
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


def run_specialist(key: str, question: str, confirm: bool = False, history: list | None = None, extra: str = "") -> str:
    spec = SPECIALISTS[key]
    allowed = set(spec["tools"])
    schemas = schemas_for(allowed)

    sys_prompt = spec["prompt"] + (("\n\n" + extra) if extra else "")
    messages = [{"role": "system", "content": sys_prompt}]
    if history:
        messages.extend(history)          # 之前的对话（只有 user/assistant 文本）
    messages.append({"role": "user", "content": question})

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
                result = run_tool(tc, confirm=confirm)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "已达到最大步数。"


def ask(question: str):
    key = route(question)
    print(f"[接待员] 交给 {key}：{SPECIALISTS[key]['desc']}")
    answer = run_specialist(key, question, confirm=True)
    print(f"\n[{key} 专家] {answer}\n")


def stream_specialist(key: str, question: str, history: list | None = None, extra: str = ""):
    """流式版专家：逐段 yield 回答文字（工具调用内部照常走，但过程不流式）。"""
    spec = SPECIALISTS[key]
    allowed = set(spec["tools"])
    schemas = schemas_for(allowed)
    sys_prompt = spec["prompt"] + (("\n\n" + extra) if extra else "")
    messages = [{"role": "system", "content": sys_prompt}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": question})

    for _ in range(6):
        kwargs = {"model": MODEL, "messages": messages, "stream": True}
        if schemas:
            kwargs["tools"] = schemas

        stream = client.chat.completions.create(**kwargs)

        content = []
        tool_calls = {}

        for chunk in stream:
            if not chunk.choices:          # 有些 chunk 只有 usage，跳过
                continue
            delta = chunk.choices[0].delta

            if delta.content:               # 有文字 → 记下并立刻 yield
                content.append(delta.content)
                yield delta.content

            if delta.tool_calls:            # 有工具调用 → 先攒着
                for td in delta.tool_calls:
                    cur = tool_calls.setdefault(td.index, {"id": "", "name": "", "arguments": ""})
                    if td.id:
                        cur["id"] = td.id
                    if td.function:
                        if td.function.name:
                            cur["name"] = td.function.name
                        if td.function.arguments:
                            cur["arguments"] += td.function.arguments

        if not tool_calls:                  # 没有工具调用 → 这轮就是最终答案，结束
            return

        # 有工具调用：把 assistant 消息和工具结果补进对话，然后继续下一轮
        messages.append({
            "role": "assistant",
            "content": "".join(content) or None,
            "tool_calls": [
                {"id": v["id"], "type": "function",
                 "function": {"name": v["name"], "arguments": v["arguments"]}}
                for _, v in sorted(tool_calls.items())
            ],
        })

        for _, v in sorted(tool_calls.items()):
            name = v["name"]
            print(f"  [调用工具] {name}({v['arguments']})")
            if name not in allowed:
                result = f"工具 {name} 不在你的可用范围内"
            else:
                try:
                    result = str(TOOLS[name](**json.loads(v["arguments"] or "{}")))
                except Exception as e:
                    result = f"工具执行出错：{type(e).__name__}: {e}"
            print(f"  [工具返回] {result[:200]}")
            messages.append({"role": "tool", "tool_call_id": v["id"], "content": result[:12000]})


if __name__ == "__main__":
    ask("年假有几天？怎么申请？")
    ask("今天 AI 领域有什么新闻？")
    ask("帮我算一下 (23+19)*3")
    ask("你好，介绍一下你自己")
    ask("帮我读一下 notes.txt")