import json
from datetime import datetime
from dotenv import load_dotenv
load_dotenv()

# ==================== 1. 工具函数 ====================

def get_current_time() -> str:
    """返回当前日期时间"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def calculator(expression: str) -> str:
    """计算数学表达式（限制字符，避免执行任意代码）"""
    allowed = set("0123456789+-*/(). %")
    if not set(expression) <= allowed:
        return "错误：表达式只能包含数字和 + - * / ( ) . %"
    try:
        return str(eval(expression, {"__builtins__": {}}, {}))
    except Exception as e:
        return f"计算失败：{e}"

def get_weather(city: str) -> str:
    """查询城市天气（假数据，真实项目应调用天气 API）"""
    fake = {"北京": "晴 12℃", "上海": "多云 18℃", "深圳": "小雨 24℃"}
    return fake.get(city, f"没有找到 {city} 的天气数据")

def read_file(path: str) -> str:
    """读取文本文件前 4000 个字符"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()[:4000]
    except Exception as e:
        return f"读取失败：{e}"

def write_file(path: str, content: str) -> str:
    """写入文本文件（危险操作，需用户确认）"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"已把 {len(content)} 个字符写入 {path}"

def web_search(query: str, max_results: int = 3) -> str:
    """用 DeepSeek Search API 搜索网页，返回格式化文本"""
    import os
    import requests

    api_key = os.getenv("API_KEY")
    url = "https://api.deepseek.com/v1/tools/search"

    try:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            json={"query": query, "count": max_results, "need_content": False},
            timeout=30,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
    except Exception as e:
        return f"搜索失败：{type(e).__name__}: {e}"

    if not results:
        return "没有搜索到结果。"

    lines = []
    for i, r in enumerate(results, 1):
        title = r.get("title", "")
        link = r.get("url", "")
        summary = (r.get("summary") or r.get("snippet") or "").replace("\n", " ")[:200]
        date = r.get("date") or ""
        lines.append(f"{i}. {title}\n   链接：{link}\n   日期：{date}\n   摘要：{summary}")
    return "\n".join(lines)

def fetch_url(url: str, start_index: int = 0, max_length: int = 5000) -> str:
    """用 MCP 服务器（mcp-server-fetch）抓取网页，返回 Markdown 文本"""
    import asyncio
    import sys
    from mcp import Client, StdioServerParameters
    from mcp.types import TextContent

    async def _run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server_fetch"],
        )
        async with Client(params) as client:
            result = await client.call_tool("fetch", {
                "url": url,
                "start_index": int(start_index or 0),
                "max_length": int(max_length or 5000),
            })
            parts = [b.text for b in result.content if isinstance(b, TextContent)]
            text = "\n".join(parts) or "（没有返回内容）"
            if result.is_error:
                text = "工具返回错误：" + text
            return text

    try:
        return asyncio.run(_run())[:8000]
    except Exception as e:
        return f"抓取失败：{type(e).__name__}: {e}"

def remember(name: str, value: str) -> str:
    """把一条关于用户的长期信息存进数据库（以后每次对话都会带上）"""
    import db
    db.set_memory(name, value)
    return f"已记住：{name} = {value}"

def recall() -> str:
    """查看已记住的关于用户的长期信息"""
    import db
    mems = db.get_memories()
    if not mems:
        return "目前没有记住任何关于用户的信息。"
    return "\n".join(f"- {m['name']}: {m['value']}" for m in mems)

def forget(name: str) -> str:
    """删除一条长期记忆"""
    import db
    db.delete_memory(name)
    return f"已忘记：{name}"

def translate(text: str, target_lang: str) -> str:
    """把一段文字翻译成目标语言（借助大模型）"""
    import os
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
    resp = client.chat.completions.create(
        model=os.getenv("MODEL", "deepseek-flash"),
        messages=[
            {"role": "system",
             "content": f"你是翻译。把用户输入的文本翻译成「{target_lang}」。只输出译文，不要解释。"},
            {"role": "user", "content": text},
        ],
    )
    return (resp.choices[0].message.content or "").strip()

def search_history(q: str) -> str:
    """搜索用户过去的所有对话内容（/ask 和 /chat），返回命中片段"""
    import db
    hits = db.search_messages(q, limit=5)
    if not hits:
        return f"历史对话里没有找到与“{q}”相关的内容。"
    lines = []
    for h in hits:
        lines.append(
            f"- [{h['source']}] 会话《{h['title']}》({h['role']})：{h['snippet']}"
        )
    return "\n".join(lines)

# 可选：知识库工具（优先 精排版 → 混合版 → 向量版 → 关键词版）
try:
    from rag_rerank import search_knowledge
    HAS_RAG = True
except Exception:
    try:
        from rag_hybrid import search_knowledge
        HAS_RAG = True
    except Exception:
        try:
            from rag_vector import search_knowledge
            HAS_RAG = True
        except Exception:
            try:
                from rag import search_knowledge
                HAS_RAG = True
            except Exception:
                search_knowledge = None
                HAS_RAG = False

# ==================== 2. 工具注册表 ====================
TOOLS = {
    "get_current_time": get_current_time,
    "calculator": calculator,
    "get_weather": get_weather,
    "read_file": read_file,
    "write_file": write_file,
    "web_search": web_search,
    "fetch_url": fetch_url,
    "remember": remember,
    "translate": translate, 
    "recall": recall,
    "forget": forget,
    "search_history": search_history,
}

if HAS_RAG:
    TOOLS["search_knowledge"] = search_knowledge

# 需要人工确认的危险工具
DANGEROUS = {"write_file"}

# ==================== 3. 给模型看的"工具说明书" ====================
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前的日期和时间",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "计算一个数学表达式，例如 '2+3*4' 或 '(10-2)/2'",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "数学表达式"}
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询某个城市的天气",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名，如 北京"}
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取一个文本文件的内容",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "文件路径"}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "把内容写入一个文本文件（会覆盖原内容）",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "文件路径"},
                    "content": {"type": "string", "description": "要写入的内容"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "搜索互联网，获取最新信息、新闻和事实资料",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                    "max_results": {"type": "integer", "description": "返回条数，默认 5"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "抓取一个网页的正文（转成 Markdown）。用户给出网址、要求总结或分析该网页时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "要抓取的网页地址，以 http:// 或 https:// 开头"},
                    "start_index": {"type": "integer", "description": "从第几个字符开始取（默认 0）；内容被截断想往后看时用"},
                    "max_length": {"type": "integer", "description": "最多取多少字符（默认 5000）"},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "记住一条关于用户的长期信息（称呼、偏好、常用资料等），以后每次对话都会带回给模型。用户说“记住…”时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "记忆的名称，比如 称呼 / 回答风格"},
                    "value": {"type": "string", "description": "记忆的内容，比如 小明 / 喜欢简短"}
                },
                "required": ["name", "value"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "translate",
            "description": "把一段文字翻译成指定语言。用户要求翻译时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "要翻译的原文"},
                    "target_lang": {"type": "string", "description": "目标语言，如 中文 / English / 日本語"}
                },
                "required": ["text", "target_lang"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "recall",
            "description": "查看当前记住的关于用户的长期信息。用户问“你记得我什么/我的偏好是什么”时使用。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "forget",
            "description": "删除一条长期记忆。用户说“忘掉/删掉……”时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "要删除的记忆名称，如 称呼"}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_history",
            "description": "搜索用户过去的所有对话记录（历史聊天），返回相关片段。用户问“我们之前聊过什么/上次那个问题”“你记得我以前问过…吗”时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {"type": "string", "description": "要搜索的关键词（简单词，如 年假、报销、广州天气）"}
                },
                "required": ["q"]
            }
        }
    },
]

if HAS_RAG:
    TOOL_SCHEMAS.append({
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "检索本地知识库文档，回答公司制度、产品等内部问题时使用",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词或问题"}
                },
                "required": ["query"],
            },
        },
    })

# ==================== 4. 执行工具调用 ====================

def run_tool(tool_call, confirm: bool = False) -> str:
    """执行一个 tool_call，返回结果字符串"""
    name = tool_call.function.name
    try:
        args = json.loads(tool_call.function.arguments or "{}")
    except json.JSONDecodeError:
        return f"参数解析失败：{tool_call.function.arguments}"

    if name not in TOOLS:
        return f"未知工具：{name}"

    if confirm and name in DANGEROUS:
        print(f"\n[需要确认] 模型想调用 {name}，参数：{args}")
        if input("允许吗？(y/n) ").strip().lower() != "y":
            return "用户拒绝执行该操作。"

    print(f"  [调用工具] {name}({args})")
    try:
        result = TOOLS[name](**args)
    except Exception as e:
        result = f"工具执行出错：{type(e).__name__}: {e}"
    print(f"  [工具返回] {str(result)[:200]} …（共 {len(str(result))} 字）")
    return str(result)
