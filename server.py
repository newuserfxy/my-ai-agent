import os
import time
import uuid
from collections import defaultdict, deque
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from openai import OpenAI
from pydantic import BaseModel

from multi_agent import SPECIALISTS, route, run_specialist
from tools import TOOL_SCHEMAS, run_tool

from pathlib import Path

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("BASE_URL"))
MODEL = os.getenv("MODEL", "deepseek-flash")

SERVER_TOKEN = os.getenv("SERVER_TOKEN", "")
RATE_LIMIT = int(os.getenv("RATE_LIMIT", "20"))

SYSTEM_PROMPT = """你是一个可以调用工具的助手。
规则：
1. 涉及实时信息、新闻或你不确定的事实时，必须调用 web_search 搜索，不要编造，并附上参考链接。
2. 回答公司制度、产品文档等内部问题时，先调用 search_knowledge 查资料，依据内容作答并注明出处。
3. 需要计算时用 calculator，需要读写文件时用对应工具。
4. 同一个问题调用一次检索就够了，不要反复用相似关键词检索。
5. 回答简洁，使用中文。"""

MAX_STEPS = 8

app = FastAPI(title="我的 AI Agent API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # 允许任何网页来源访问这个 API
    allow_methods=["*"],
    allow_headers=["*"],       # 允许 x-api-key 这个请求头
)

# ---------- 鉴权 + 限流 ----------
_hits: dict[str, deque] = defaultdict(deque)


def guard(x_api_key: str = Header(default="", alias="x-api-key")):
    """鉴权 + 简单限流，挂在需要保护的接口上"""
    if not SERVER_TOKEN:
        raise HTTPException(status_code=500, detail="服务器未配置 SERVER_TOKEN")
    if x_api_key != SERVER_TOKEN:
        raise HTTPException(status_code=401, detail="无效的 API Key")

    now = time.time()
    q = _hits[x_api_key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="请求太频繁，请稍后再试")
    q.append(now)


# ---------- 数据结构 ----------
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    tools_used: list[str] = []


class AskRequest(BaseModel):
    message: str
    session_id: Optional[str] = None      # 不传就自动新建


class AskResponse(BaseModel):
    session_id: str                        # 返回这次用的会话号
    agent: str
    agent_desc: str
    reply: str


# ---------- 单 Agent 版（带 session 记忆） ----------
SESSIONS: dict[str, list] = {}
ASK_SESSIONS: dict[str, list] = {}
ASK_META: dict[str, dict] = {}      # session_id → {"title": "...", "updated": 时间戳}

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


# ---------- 接口 ----------
@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL}


@app.post("/chat", response_model=ChatResponse, dependencies=[Depends(guard)])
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


@app.post("/ask", response_model=AskResponse, dependencies=[Depends(guard)])
def ask(req: AskRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    session_id = req.session_id or uuid.uuid4().hex[:8]
    history = ASK_SESSIONS.setdefault(session_id, [])

    # 记下/更新标题与时间：标题取这个会话的第一句话的前 20 个字
    meta = ASK_META.setdefault(session_id, {
        "title": req.message.strip()[:20] or "新会话",
        "updated": 0,
    })
    meta["updated"] = int(time.time())

    key = route(req.message)
    reply = run_specialist(key, req.message, history=history)

    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": reply})
    ASK_SESSIONS[session_id] = history[-10:]

    return AskResponse(
        session_id=session_id,
        agent=key,
        agent_desc=SPECIALISTS[key]["desc"],
        reply=reply,
    )


@app.get("/ask/sessions", dependencies=[Depends(guard)])
def list_ask_sessions():
    """列出所有会话（新的在前）"""
    items = []
    for sid, msgs in ASK_SESSIONS.items():
        meta = ASK_META.get(sid, {})
        items.append({
            "session_id": sid,
            "title": meta.get("title", "新会话"),
            "messages": len(msgs),
            "updated": meta.get("updated", 0),
        })
    items.sort(key=lambda x: x["updated"], reverse=True)
    return {"sessions": items}


@app.get("/ask/sessions/{session_id}", dependencies=[Depends(guard)])
def get_ask_session(session_id: str):
    """取回某个会话的完整问答（用来在网页上“翻开旧对话”）"""
    if session_id not in ASK_SESSIONS:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {
        "session_id": session_id,
        "title": ASK_META.get(session_id, {}).get("title", "新会话"),
        "messages": ASK_SESSIONS[session_id],
    }


@app.delete("/ask/sessions/{session_id}", dependencies=[Depends(guard)])
def clear_ask_session(session_id: str):
    ASK_SESSIONS.pop(session_id, None)
    ASK_META.pop(session_id, None)
    return {"status": "cleared"}


@app.delete("/ask/sessions", dependencies=[Depends(guard)])
def clear_all_ask_sessions():
    """清空所有会话"""
    count = len(ASK_SESSIONS)
    ASK_SESSIONS.clear()
    ASK_META.clear()
    return {"status": "cleared", "count": count}


# 把 frontend 文件夹当作静态网页挂到 /ui 路径下
BASE_DIR = Path(__file__).resolve().parent
app.mount("/ui", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="ui")


@app.get("/")
def root():
    return RedirectResponse("/ui/")