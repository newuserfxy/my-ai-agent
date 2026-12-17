# 我的 AI Agent

从零构建的 AI Agent 学习项目。

## 功能
- 大模型多轮对话、Function Calling
- 工具：时间、计算器、天气、读写文件、联网搜索(DeepSeek Search API)、本地知识库检索(RAG)
- MCP 工具接入
- Streamlit 网页界面、FastAPI 接口、Docker 部署

## 快速开始
1. 创建虚拟环境并安装依赖
python -m venv .venv .venv\Scripts\activate pip install -r requirements.txt
2. 复制 `.env.example` 为 `.env`，填入自己的 API Key
3. 运行
python agent_v3.py # 命令行 streamlit run app.py # 网页 uvicorn server:app --reload --port 8000 # API

## 目录结构
- `tools.py` 工具定义；`rag.py` 知识库检索；`history.py` 记忆持久化
- `agent_v3.py` / `app.py` / `server.py` 三种入口
- `mcp_agent.py` MCP 接入；`Dockerfile` 容器化