import os
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from openai import OpenAI
from dotenv import load_dotenv

from tools import TOOL_SCHEMAS, run_tool
from multi_agent import route, run_specialist, SPECIALISTS

load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
规则：
1. 涉及实时信息、新闻或你不确定的事实时，必须调用 web_search 搜索，不要编造，并附上参考链接。
2. 回答公司制度、产品文档等内部问题时，先调用 search_knowledge 查资料，依据内容作答并注明出处。
3. 需要计算时用 calculator，需要读写文件时用对应工具。
4. 同一个问题调用一次检索就够了，不要反复用相似关键词检索。
5. 回答简洁，使用中文。"""

MAX_STEPS = 8

app = FastAPI(title="我的 AI Agent API", version="0.1.0")

# 每个会话的历史，放在内存里（重启就没了；生产环境应换数据库）
SESSIONS: dict[str, list] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None   # 不传就自动新建一个会话


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    tools_used: list[str] = []


class AskRequest(BaseModel):
    message: str


class AskResponse(BaseModel):
    agent: str          # 由哪个专家回答：docs / web / calc / general / file
    agent_desc: str     # 专家的描述，方便调用方展示
    reply: str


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


def run_agent(messages):
    """返回 (最终回答, 用到的工具名列表)"""
    tools_used = []
    for _ in range(MAX_STEPS):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS
        )
        msg = resp.choices[0].message
        messages.append(to_dict(msg))

        if not msg.tool_calls:
            return msg.content or "（无内容）", tools_used

        for tc in msg.tool_calls:
            tools_used.append(tc.function.name)
            result = run_tool(tc)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

    return "已达到最大步数，停止。", tools_used


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    session_id = req.session_id or uuid.uuid4().hex[:8]
    if session_id not in SESSIONS:
        SESSIONS[session_id] = [{"role": "system", "content": SYSTEM_PROMPT}]

    messages = SESSIONS[session_id]
    messages.append({"role": "user", "content": req.message})
    reply, tools_used = run_agent(messages)

    return ChatResponse(session_id=session_id, reply=reply, tools_used=tools_used)


@app.delete("/sessions/{session_id}")
def clear_session(session_id: str):
    SESSIONS.pop(session_id, None)
    return {"status": "cleared"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    key = route(req.message)                     # 接待员分诊
    reply = run_specialist(key, req.message)      # 专家作答（confirm=False，不阻塞）
    return AskResponse(
        agent=key,
        agent_desc=SPECIALISTS[key]["desc"],
        reply=reply,
    )