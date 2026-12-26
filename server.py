import os
import logging
import time
import uuid
import db
import json
import io
import base64
import requests
from collections import defaultdict, deque
from typing import Optional
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile, File, Form
from openai import OpenAI
from pydantic import BaseModel
from multi_agent import SPECIALISTS, route, run_specialist, stream_specialist
from tools import TOOL_SCHEMAS, run_tool, TOOLS
from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse, Response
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
5. 回答简洁，使用中文。
6. 用户给出网址要求总结或分析时，先用 fetch_url 抓取该网页内容，再作答。"""

MAX_STEPS = 8

MAX_CHAT_MESSAGES = int(os.getenv("MAX_CHAT_MESSAGES", "20"))

def trim_chat_messages(messages: list) -> list:
    """只保留 system + 最近若干条；并保证不以 tool 消息开头"""
    if len(messages) <= MAX_CHAT_MESSAGES:
        return messages

    system = messages[0]
    tail = messages[-(MAX_CHAT_MESSAGES - 1):]

    while tail and tail[0].get("role") == "tool":
        tail = tail[1:]

    return [system] + tail

app = FastAPI(title="我的 AI Agent API", version="0.1.0")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("agent")

START_TIME = time.time()
STATS = {
    "requests": 0,
    "errors": 0,
    "by_path": {},
}
KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"
KNOWLEDGE_DIR.mkdir(exist_ok=True)

def _refresh_knowledge_caches():
    """知识库变化后，清掉两套检索的内存缓存"""
    try:
        import rag_vector
        rag_vector.reset_cache()
    except Exception:
        pass
    try:
        import rag_hybrid
        rag_hybrid.reset_cache()
    except Exception:
        pass
    try:
        import rag_rerank
        rag_rerank.reset_cache()        # ← 新增
    except Exception:
        pass

db.init_db()          # 启动时建表（已存在则不动）

def _memory_block() -> str:
    """把长期记忆拼成一段文字，拼进系统提示用；没有就返回空串"""
    mems = db.get_memories()
    if not mems:
        return ""
    lines = ["以下是关于用户的长期记忆（请遵守）："]
    for m in mems:
        lines.append(f"- {m['name']}: {m['value']}")
    return "\n".join(lines)

def _lang_hint(question: str) -> str:
    """超简单的语言判断：问题里有汉字 → 中文；否则 → 英文"""
    for ch in question:
        if "\u4e00" <= ch <= "\u9fff":
            return "用户使用中文提问，请用中文回答。"
    return "The user is writing in English; please answer in English。"

def _extra_for(question: str) -> str:
    """要给模型的“额外说明”：长期记忆 + 语言提示"""
    parts = []
    mem = _memory_block()
    if mem:
        parts.append(mem)
    parts.append(_lang_hint(question))
    return "\n\n".join(parts)

def _system_with_memory(question: str = "") -> str:
    extra = _extra_for(question) if question else _memory_block()
    return SYSTEM_PROMPT + (("\n\n" + extra) if extra else "")

def _auto_extract_memories(recent: list):
    """从最近对话里自动提炼“关于用户的长期信息”，存进 memories 表。
    失败了就忽略——不能因为提炼失败把正常回答搞挂。"""
    lines = []
    for m in recent[-8:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            lines.append(f"{m['role']}: {str(m['content'])[:300]}")
    if not lines:
        return

    prompt = (
        "从下面这段对话中，提炼出“关于用户的、长期有效的信息”"
        "（例如：称呼、职业、城市、回答偏好、常用资料）。\n"
        "只输出 JSON 数组，每项形如 {\"name\":\"...\",\"value\":\"...\"}；没有就输出 []。\n"
        "不要输出解释。\n\n" + "\n".join(lines)
    )
    try:
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        raw = (resp.choices[0].message.content or "").strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        items = json.loads(raw)
        for it in items:
            name = str(it.get("name", "")).strip()[:30]
            value = str(it.get("value", "")).strip()[:200]
            if name and value:
                db.set_memory(name, value)
        print("  [自动记忆] 提炼到", len(items), "条")
    except Exception as e:
        print("  [自动记忆] 失败:", e)

def _make_title(question: str, reply: str) -> str:
    """让模型给对话起个短标题；失败就用问题前 20 字兜底"""
    try:
        resp = client.chat.completions.create(
            model=MODEL,
            temperature=0,
            messages=[{
                "role": "user",
                "content": "给下面这段对话起一个简短中文标题（不超过 10 个字，不要引号、不要标点），只输出标题。\n\n"
                           f"用户：{question[:200]}\n助手：{reply[:200]}",
            }],
        )
        t = (resp.choices[0].message.content or "").strip()
        t = t.strip("《》\"'“”‘’").splitlines()[0].strip()
        return t[:20] or question.strip()[:20]
    except Exception:
        return question.strip()[:20]

def _summarize_messages(msgs: list) -> str:
    """把一串消息拼起来交给模型，生成 3~5 句中文摘要"""
    lines = []
    for m in msgs:
        role = m.get("role")
        content = m.get("content")
        if role in ("user", "assistant") and content:
            lines.append(f"{role}: {str(content)[:400]}")
    text = "\n".join(lines)[-6000:]
    if not text.strip():
        return "（没有可总结的内容）"

    resp = client.chat.completions.create(
        model=MODEL,
        temperature=0.3,
        timeout=60,
        messages=[{
            "role": "user",
            "content": "请用 3~5 句中文总结下面这段对话：说清用户问了什么、得出了什么结论。\n\n" + text,
        }],
    )
    return (resp.choices[0].message.content or "").strip()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # 允许任何网页来源访问这个 API
    allow_methods=["*"],
    allow_headers=["*"],       # 允许 x-api-key 这个请求头
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.time()
    response = await call_next(request)
    ms = (time.time() - t0) * 1000

    path = request.url.path
    STATS["requests"] += 1
    STATS["by_path"][path] = STATS["by_path"].get(path, 0) + 1
    if response.status_code >= 400:
        STATS["errors"] += 1

    logger.info("%s %s -> %s (%.0f ms)", request.method, path, response.status_code, ms)
    return response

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

class TTSRequest(BaseModel):
    text: str
    voice_id: Optional[str] = None          # 可选：stella / tide

class AskRequest(BaseModel):
    message: str
    session_id: Optional[str] = None      # 不传就自动新建

class AskResponse(BaseModel):
    session_id: str                        # 返回这次用的会话号
    agent: str
    agent_desc: str
    reply: str

# ---------- 单 Agent 版（带 session 记忆） ----------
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

def stream_agent(messages):
    """流式版单 Agent：逐段 yield 文本；内部照常处理工具调用。"""
    for _ in range(MAX_STEPS):
        stream = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS, stream=True
        )
        content = []
        tool_calls = {}

        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                content.append(delta.content)
                yield delta.content
            if delta.tool_calls:
                for td in delta.tool_calls:
                    cur = tool_calls.setdefault(td.index, {"id": "", "name": "", "arguments": ""})
                    if td.id:
                        cur["id"] = td.id
                    if td.function:
                        if td.function.name:
                            cur["name"] = td.function.name
                        if td.function.arguments:
                            cur["arguments"] += td.function.arguments

        if not tool_calls:
            messages.append({"role": "assistant", "content": "".join(content) or None})
            return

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
            try:
                args = json.loads(v["arguments"] or "{}")
                result = str(TOOLS[name](**args))
            except Exception as e:
                result = f"工具执行出错：{type(e).__name__}: {e}"
            print(f"  [工具返回] {result[:200]}")
            messages.append({"role": "tool", "tool_call_id": v["id"], "content": result})

# ---------- 接口 ----------
@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL}

@app.get("/search", dependencies=[Depends(guard)])
def search_history(q: str, limit: int = 20):
    if not q.strip():
        raise HTTPException(status_code=400, detail="q 不能为空")
    return {"q": q, "hits": db.search_messages(q, limit)}

@app.post("/chat", response_model=ChatResponse, dependencies=[Depends(guard)])
def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    session_id = req.session_id or uuid.uuid4().hex[:8]

    # 从数据库取历史；没有就新建（带 system 提示）
    messages = db.get_chat_messages(session_id)
    is_new = messages is None                                # ← 加这一行
    if is_new:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if messages is None:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages = trim_chat_messages(messages)                       # ← 发之前先裁

    messages[0] = {"role": "system", "content": _system_with_memory(req.message)}   # 本次带上记忆
    messages.append({"role": "user", "content": req.message})
    reply, tools_used = run_agent(messages)

    messages[0] = {"role": "system", "content": SYSTEM_PROMPT}           # 存库前还原，别把记忆写死进去
    db.save_chat_messages(session_id, trim_chat_messages(messages))   # ← 存之前再裁
    if is_new:
        db.set_chat_title(session_id, _make_title(req.message, reply))
    _auto_extract_memories(messages)
    return ChatResponse(session_id=session_id, reply=reply, tools_used=tools_used)

@app.post("/chat/stream", dependencies=[Depends(guard)])
def chat_stream(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    session_id = req.session_id or uuid.uuid4().hex[:8]

    messages = db.get_chat_messages(session_id)
    is_new = messages is None                                # ← 加这一行
    if is_new:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if messages is None:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages = trim_chat_messages(messages)
    
    messages[0] = {"role": "system", "content": _system_with_memory(req.message)}
    messages.append({"role": "user", "content": req.message})

    def gen():
        yield _sse({"type": "meta", "session_id": session_id})
        parts = []
        try:
            for piece in stream_agent(messages):
                parts.append(piece)
                yield _sse({"type": "delta", "text": piece})
        except Exception as e:
            yield _sse({"type": "error", "detail": f"{type(e).__name__}: {e}"})
        messages[0] = {"role": "system", "content": SYSTEM_PROMPT}
        db.save_chat_messages(session_id, trim_chat_messages(messages))
        if is_new: 
            db.set_chat_title(session_id, _make_title(req.message, "".join(parts)))
        _auto_extract_memories(messages)
        yield _sse({"type": "done", "session_id": session_id, "reply": "".join(parts)})

    return StreamingResponse(gen(), media_type="text/event-stream")

@app.post("/ask", response_model=AskResponse, dependencies=[Depends(guard)])
def ask(req: AskRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    session_id = req.session_id or uuid.uuid4().hex[:8]

    history = db.get_history(session_id, limit=10)       # 从数据库取最近 10 条
    db.touch_session(session_id, req.message.strip()[:20] or "新会话")

    key = route(req.message)
    reply = run_specialist(key, req.message, history=history, extra=_extra_for(req.message))

    db.add_message(session_id, "user", req.message)      # 存进数据库
    db.add_message(session_id, "assistant", reply)

    _auto_extract_memories(history + [
        {"role": "user", "content": req.message},
        {"role": "assistant", "content": reply},
    ])
    if not history:
        db.set_session_title(session_id, _make_title(req.message, reply))
    return AskResponse(
        session_id=session_id,
        agent=key,
        agent_desc=SPECIALISTS[key]["desc"],
        reply=reply,
    )

@app.post("/ask/stream", dependencies=[Depends(guard)])
def ask_stream(req: AskRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    session_id = req.session_id or uuid.uuid4().hex[:8]
    history = db.get_history(session_id, limit=10)
    db.touch_session(session_id, req.message.strip()[:20] or "新会话")
    key = route(req.message)

    def gen():
        yield _sse({"type": "meta", "session_id": session_id,
                    "agent": key, "agent_desc": SPECIALISTS[key]["desc"]})
        parts = []
        try:
            for piece in stream_specialist(key, req.message, history=history, extra=_extra_for(req.message)):
                parts.append(piece)
                yield _sse({"type": "delta", "text": piece})
        except Exception as e:
            yield _sse({"type": "error", "detail": f"{type(e).__name__}: {e}"})

        reply = "".join(parts)
        db.add_message(session_id, "user", req.message)
        db.add_message(session_id, "assistant", reply)
        _auto_extract_memories(history + [
            {"role": "user", "content": req.message},
            {"role": "assistant", "content": reply},
        ])
        if not history:
            db.set_session_title(session_id, _make_title(req.message, reply))
        yield _sse({"type": "done", "session_id": session_id, "reply": reply})

    return StreamingResponse(gen(), media_type="text/event-stream")

@app.post("/voice/ask", dependencies=[Depends(guard)])
async def voice_ask(file: UploadFile = File(...)):
    """上传音频 → DeepSeek ASR 转文字 → 走多专家 → 返回 {text, reply}"""
    content = await file.read()
    if len(content) > 10_000_000:
        raise HTTPException(status_code=400, detail="音频太大（上限 10MB）")

    asr_url = os.getenv("ASR_URL", "https://api.deepseek.com/v1/tools/asr")
    try:
        r = requests.post(
            asr_url,
            headers={"Authorization": f"Bearer {os.getenv('API_KEY', '')}"},
            files={"file": (file.filename or "speech.wav", content)},
            timeout=120,
        )
        r.raise_for_status()
        data = r.json()
        text = (data.get("text") or "").strip()
    except Exception as e:
        # 把服务端原文也带出来，方便排查（例如格式不支持）
        detail = ""
        try:
            detail = r.text[:300]
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=f"语音转文字失败：{e} {detail}")

    if not text:
        raise HTTPException(status_code=400, detail="没有识别出文字")

    session_id = uuid.uuid4().hex[:8]
    db.touch_session(session_id, text[:20] or "语音会话")

    key = route(text)
    reply = run_specialist(key, text, history=[], extra=_extra_for(text))
    db.add_message(session_id, "user", text)
    db.add_message(session_id, "assistant", reply)

    return {
        "text": text,
        "agent": key,
        "agent_desc": SPECIALISTS[key]["desc"],
        "session_id": session_id,
        "reply": reply,
    }

@app.post("/vision/ask", dependencies=[Depends(guard)])
async def vision_ask(file: UploadFile = File(...),
                     question: str = Form("请描述一下这张图片")):
    """上传图片 + 问题 → 视觉模型回答"""
    content = await file.read()
    if len(content) > 8_000_000:
        raise HTTPException(status_code=400, detail="图片太大（上限 8MB）")

    mime = file.content_type or "image/png"
    data_url = "data:" + mime + ";base64," + base64.b64encode(content).decode()

    try:
        resp = client.chat.completions.create(
            model=os.getenv("VISION_MODEL", "deepseek-vl"),
            timeout=60,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": question},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }],
        )
        reply = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"识图失败：{e}")

    return {"question": question, "reply": reply}

@app.post("/tts", dependencies=[Depends(guard)])
def tts(req: TTSRequest):
    """文字 → DeepSeek TTS → 返回 audio/wav"""
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text 不能为空")
    text = text[:2000]                       # 限一下长度，别一不小心读一整本书

    try:
        r = requests.post(
            "https://api.deepseek.com/v1/tools/tts",
            headers={"Authorization": f"Bearer {os.getenv('API_KEY', '')}"},
            json={
                "text": text,
                "voice_id": req.voice_id or "stella",   # stella 女声 / tide 男声
                "format": "wav",
            },
            timeout=120,
        )
        r.raise_for_status()
        audio = r.content
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"语音合成失败：{e}")

    return Response(content=audio, media_type="audio/wav")

@app.get("/ask/sessions/{session_id}/summary", dependencies=[Depends(guard)])
def ask_session_summary(session_id: str):
    msgs = db.get_history(session_id, limit=100)
    if not msgs:
        raise HTTPException(status_code=404, detail="会话不存在或无消息")
    text = _summarize_messages(msgs)
    db.set_session_summary(session_id, text)
    return {"session_id": session_id, "summary": text}

@app.get("/chat/sessions/{session_id}/summary", dependencies=[Depends(guard)])
def chat_session_summary(session_id: str):
    msgs = db.get_chat_messages(session_id)
    if not msgs:
        raise HTTPException(status_code=404, detail="会话不存在或无消息")
    text = _summarize_messages(msgs)
    db.set_chat_summary(session_id, text)
    return {"session_id": session_id, "summary": text}

@app.get("/ask/sessions", dependencies=[Depends(guard)])
def list_ask_sessions():
    return {"sessions": db.list_sessions()}

@app.get("/ask/sessions/{session_id}", dependencies=[Depends(guard)])
def get_ask_session(session_id: str):
    s = db.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return s

@app.delete("/ask/sessions/{session_id}", dependencies=[Depends(guard)])
def clear_ask_session(session_id: str):
    db.delete_session(session_id)
    return {"status": "cleared"}

@app.get("/chat/sessions", dependencies=[Depends(guard)])
def list_chat_sessions():
    return {"sessions": db.list_chat_sessions()}

@app.get("/chat/sessions/{session_id}", dependencies=[Depends(guard)])
def get_chat_session(session_id: str):
    s = db.get_chat_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return s

@app.delete("/chat/sessions", dependencies=[Depends(guard)])
def clear_all_chat_sessions():
    return {"status": "cleared", "count": db.clear_all_chat_sessions()}

@app.delete("/ask/sessions", dependencies=[Depends(guard)])
def clear_all_ask_sessions():
    count = db.clear_all_sessions()
    return {"status": "cleared", "count": count}

@app.delete("/sessions/{session_id}", dependencies=[Depends(guard)])
def clear_session(session_id: str):
    db.delete_chat_session(session_id)
    return {"status": "cleared"}

# 把 frontend 文件夹当作静态网页挂到 /ui 路径下
BASE_DIR = Path(__file__).resolve().parent
app.mount("/ui", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="ui")

@app.get("/")
def root():
    return RedirectResponse("/ui/")

@app.get("/knowledge/files", dependencies=[Depends(guard)])
def list_knowledge_files():
    items = []
    for p in sorted(KNOWLEDGE_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in (".md", ".txt"):
            items.append({"name": p.name, "size": p.stat().st_size})
    return {"files": items}

@app.post("/knowledge/upload", dependencies=[Depends(guard)])
async def upload_knowledge_file(file: UploadFile = File(...)):
    name = os.path.basename(file.filename or "")
    lower = name.lower()
    if not lower.endswith((".md", ".txt", ".pdf")):
        raise HTTPException(status_code=400, detail="只支持 .md / .txt / .pdf 文件")

    content = await file.read()
    if len(content) > 5_000_000:
        raise HTTPException(status_code=400, detail="文件太大（上限 5MB）")

    if lower.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            pages = []
            for page in reader.pages:
                try:
                    pages.append(page.extract_text() or "")
                except Exception:
                    pages.append("")
            text = "\n\n".join(p for p in pages if p.strip())
            if not text.strip():
                raise HTTPException(status_code=400, detail="PDF 里没提取到文字（可能是扫描件）")
            name = name[:-4] + ".md"                 # 存成 .md，现有流程直接能读
            (KNOWLEDGE_DIR / name).write_text(text, encoding="utf-8")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"PDF 解析失败：{e}")
    else:
        (KNOWLEDGE_DIR / name).write_bytes(content)

    _refresh_knowledge_caches()
    return {"filename": name, "size": len(content)}

@app.delete("/knowledge/files/{name}", dependencies=[Depends(guard)])
def delete_knowledge_file(name: str):
    safe = os.path.basename(name)
    p = KNOWLEDGE_DIR / safe
    if not p.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    p.unlink()
    _refresh_knowledge_caches()
    return {"deleted": safe}

@app.get("/memories", dependencies=[Depends(guard)])
def list_memories():
    return {"memories": db.get_memories()}

@app.delete("/memories/{name}", dependencies=[Depends(guard)])
def delete_memory(name: str):
    db.delete_memory(name)
    return {"status": "deleted"}

@app.get("/stats", dependencies=[Depends(guard)])
def stats():
    return {
        "uptime_seconds": int(time.time() - START_TIME),
        "requests": STATS["requests"],
        "errors": STATS["errors"],
        "by_path": STATS["by_path"],
        "ask_sessions": len(db.list_sessions()),
        "chat_sessions": db.count_chat_sessions(),
    }

def _sse(obj) -> str:
    """Server-Sent Events 一条消息的格式"""
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
