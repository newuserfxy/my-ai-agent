"""会话存储：用 SQLite（本地文件数据库），让 /ask 的记忆重启不丢。"""
import json
import os
import sqlite3
import time
from contextlib import contextmanager

# 数据库文件路径（可以改）；默认放 data/sessions.db
DB_PATH = os.getenv("DB_PATH", "data/sessions.db")

def _connect():
    """打开数据库连接；目录不存在就创建"""
    d = os.path.dirname(DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row        # 行能按列名取值：row["title"]
    return conn

@contextmanager
def _db():
    """with _db() as conn: ...  自动 commit & 关闭连接"""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    """建表（幂等）：第一次运行会创建，之后重复调用也没事"""
    with _db() as conn:
        # ---- /ask 的会话表 ----
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                title      TEXT,
                updated    INTEGER NOT NULL,
                summary    TEXT
            )
        """)

        # ---- /ask 的消息表 ----
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role       TEXT NOT NULL,
                content    TEXT NOT NULL
            )
        """)

        # ---- /chat 的会话表（messages 是整串 JSON） ----
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT PRIMARY KEY,
                messages   TEXT NOT NULL,
                updated    INTEGER NOT NULL,
                title      TEXT,
                summary    TEXT
            )
        """)

        # ---- 长期记忆表 ----
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                name    TEXT PRIMARY KEY,
                value   TEXT NOT NULL,
                updated INTEGER NOT NULL
            )
        """)

        # ---- 老库补列（列已存在会报错 → 忽略） ----
        for stmt in (
            "ALTER TABLE sessions ADD COLUMN summary TEXT",
            "ALTER TABLE chat_sessions ADD COLUMN title TEXT",
            "ALTER TABLE chat_sessions ADD COLUMN summary TEXT",
        ):
            try:
                conn.execute(stmt)
            except Exception:
                pass

        # ---- 索引（加速按会话查消息 / 按时间排序，可选） ----
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_updated ON chat_sessions(updated)")

def get_history(session_id: str, limit: int = 10):
    """取某个会话最近的 N 条消息，按时间正序（老的在前）"""
    with _db() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

def add_message(session_id: str, role: str, content: str):
    with _db() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content),
        )

def touch_session(session_id: str, title: str | None = None):
    """新会话就建一行（带标题）；已存在就只更新 updated 时间（标题不变）"""
    now = int(time.time())
    with _db() as conn:
        row = conn.execute(
            "SELECT session_id FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO sessions (session_id, title, updated) VALUES (?, ?, ?)",
                (session_id, title or "新会话", now),
            )
        else:
            conn.execute("UPDATE sessions SET updated=? WHERE session_id=?", (now, session_id))

def list_sessions(limit: int = 50):
    with _db() as conn:
        rows = conn.execute(
            "SELECT s.session_id, s.title, s.updated, s.summary, "
            "(SELECT COUNT(*) FROM messages m WHERE m.session_id = s.session_id) AS n "
            "FROM sessions s ORDER BY s.updated DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "session_id": r["session_id"],
            "title": r["title"] or "新会话",
            "messages": r["n"],
            "updated": r["updated"],
            "summary": r["summary"] or "",
        }
        for r in rows
    ]

def list_chat_sessions():
    with _db() as conn:
        rows = conn.execute(
            "SELECT session_id, messages, updated, title, summary "
            "FROM chat_sessions ORDER BY updated DESC"
        ).fetchall()

    out = []
    for r in rows:
        try:
            msgs = json.loads(r["messages"])
        except Exception:
            msgs = []

        title = (r["title"] or "").strip()
        if not title:
            title = "新会话"
            for m in msgs:
                if m.get("role") == "user" and m.get("content"):
                    title = m["content"].strip()[:20]
                    break

        shown = [m for m in msgs if m.get("role") in ("user", "assistant") and m.get("content")]
        out.append({
            "session_id": r["session_id"],
            "title": title,
            "messages": len(shown),
            "updated": r["updated"],
            "summary": r["summary"] or "",
        })
    return out


def get_session(session_id: str):
    """取一个会话的全部内容；不存在返回 None"""
    with _db() as conn:
        s = conn.execute(
            "SELECT session_id, title FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()
        if s is None:
            return None
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
    return {
        "session_id": s["session_id"],
        "title": s["title"],
        "messages": [{"role": r["role"], "content": r["content"]} for r in rows],
    }

def delete_session(session_id: str):
    with _db() as conn:
        conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))

def clear_all_sessions():
    """清空所有会话，返回清掉了几个"""
    with _db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        conn.execute("DELETE FROM messages")
        conn.execute("DELETE FROM sessions")
    return n

def get_chat_messages(session_id: str):
    """取 /chat 的完整消息列表；没有就返回 None"""
    with _db() as conn:
        row = conn.execute(
            "SELECT messages FROM chat_sessions WHERE session_id=?", (session_id,)
        ).fetchone()
    if row is None:
        return None
    return json.loads(row["messages"])

def save_chat_messages(session_id: str, messages: list):
    """把整串消息存成 JSON（有就覆盖，没有就插入）"""
    data = json.dumps(messages, ensure_ascii=False)
    now = int(time.time())
    with _db() as conn:
        conn.execute("""
            INSERT INTO chat_sessions (session_id, messages, updated)
            VALUES (?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                messages = excluded.messages,
                updated  = excluded.updated
        """, (session_id, data, now))

def delete_chat_session(session_id: str):
    with _db() as conn:
        conn.execute("DELETE FROM chat_sessions WHERE session_id=?", (session_id,))

def count_chat_sessions():
    with _db() as conn:
        return conn.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0]

def get_chat_session(session_id: str):
    """取 /chat 会话里能显示给用户的部分（只要 user / assistant 的文字）"""
    with _db() as conn:
        row = conn.execute(
            "SELECT messages FROM chat_sessions WHERE session_id=?", (session_id,)
        ).fetchone()
    if row is None:
        return None

    msgs = json.loads(row["messages"])
    shown = [
        {"role": m["role"], "content": m["content"]}
        for m in msgs
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    return {"session_id": session_id, "messages": shown}

def clear_all_chat_sessions():
    """清空所有 /chat 会话"""
    with _db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0]
        conn.execute("DELETE FROM chat_sessions")
    return n

def set_session_summary(session_id: str, summary: str):
    with _db() as conn:
        conn.execute("UPDATE sessions SET summary=? WHERE session_id=?", (summary, session_id))

def set_chat_summary(session_id: str, summary: str):
    with _db() as conn:
        conn.execute("UPDATE chat_sessions SET summary=? WHERE session_id=?", (summary, session_id))

def set_memory(name: str, value: str):
    """写入/覆盖一条长期记忆"""
    with _db() as conn:
        conn.execute("""
            INSERT INTO memories (name, value, updated) VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                value   = excluded.value,
                updated = excluded.updated
        """, (name, value, int(time.time())))

def get_memories():
    """取出所有长期记忆"""
    with _db() as conn:
        rows = conn.execute("SELECT name, value FROM memories ORDER BY name").fetchall()
    return [{"name": r["name"], "value": r["value"]} for r in rows]

def delete_memory(name: str):
    with _db() as conn:
        conn.execute("DELETE FROM memories WHERE name=?", (name,))

def set_session_title(session_id: str, title: str):
    """改 /ask 会话的标题"""
    with _db() as conn:
        conn.execute("UPDATE sessions SET title=? WHERE session_id=?", (title, session_id))

def set_chat_title(session_id: str, title: str):
    """改 /chat 会话的标题"""
    with _db() as conn:
        conn.execute("UPDATE chat_sessions SET title=? WHERE session_id=?", (title, session_id))

def _snippet(text: str, q: str, width: int = 60) -> str:
    """截一段包含 q 的上下文（前后各 width 字）"""
    i = text.lower().find(q.lower())
    if i < 0:
        return text[: width * 2]
    start = max(0, i - width)
    end = min(len(text), i + len(q) + width)
    return ("…" if start > 0 else "") + text[start:end] + ("…" if end < len(text) else "")


def search_messages(q: str, limit: int = 20):
    """在 /ask 和 /chat 的聊天内容里搜关键字，返回命中片段"""
    q = (q or "").strip()
    if not q:
        return []
    like = f"%{q}%"
    hits = []

    with _db() as conn:
        # --- /ask 的消息（一条条存） ---
        rows = conn.execute(
            "SELECT m.session_id, m.role, m.content, s.title "
            "FROM messages m LEFT JOIN sessions s ON s.session_id = m.session_id "
            "WHERE m.content LIKE ? ORDER BY m.id DESC LIMIT ?",
            (like, limit),
        ).fetchall()
        for r in rows:
            hits.append({
                "source": "ask",
                "session_id": r["session_id"],
                "title": r["title"] or "新会话",
                "role": r["role"],
                "snippet": _snippet(r["content"] or "", q),
            })

        # --- /chat 的会话（整串 JSON，要先解析再搜） ---
        rows = conn.execute(
            "SELECT session_id, messages, title FROM chat_sessions "
            "ORDER BY updated DESC LIMIT 200"
        ).fetchall()

    for r in rows:
        try:
            msgs = json.loads(r["messages"])
        except Exception:
            continue
        for m in msgs:
            content = m.get("content")
            if (m.get("role") in ("user", "assistant")
                    and content and q.lower() in str(content).lower()):
                hits.append({
                    "source": "chat",
                    "session_id": r["session_id"],
                    "title": r["title"] or "新会话",
                    "role": m.get("role"),
                    "snippet": _snippet(str(content), q),
                })

    return hits[:limit]