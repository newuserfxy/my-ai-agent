import os
import streamlit as st
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool
from history import load_history, save_history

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

st.set_page_config(page_title="我的 AI Agent", page_icon="🤖")
st.title("🤖 我的 AI Agent")

# ---------- 侧边栏 ----------
with st.sidebar:
    st.header("设置")
    st.write(f"模型：`{MODEL}`")
    if st.button("🗑 清空对话"):
        st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        save_history(st.session_state.messages)
        st.rerun()


def to_dict(msg):
    """把模型回复转成可 JSON 序列化的字典"""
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
    for _ in range(MAX_STEPS):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS
        )
        msg = resp.choices[0].message
        messages.append(to_dict(msg))

        if not msg.tool_calls:
            return msg.content or "（无内容）"

        for tc in msg.tool_calls:
            with st.status(f"🔧 调用工具：{tc.function.name}", expanded=True) as status:
                st.code(tc.function.arguments or "{}", language="json")
                result = run_tool(tc)
                st.write(result)
                status.update(label=f"✅ {tc.function.name} 完成", state="complete")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

    return "已达到最大步数，停止。"


# ---------- 初始化会话 ----------
if "messages" not in st.session_state:
    loaded = load_history()
    st.session_state.messages = loaded if loaded else [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

# ---------- 渲染历史 ----------
for m in st.session_state.messages:
    if m["role"] in ("user", "assistant") and m.get("content"):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

# ---------- 输入框 ----------
if prompt := st.chat_input("输入你的问题..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("思考中..."):
            answer = run_agent(st.session_state.messages)
        st.markdown(answer)

    save_history(st.session_state.messages)