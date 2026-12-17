# 我的 AI Agent

一个从零开始学习构建的 AI Agent 项目：手写 Agent 循环，接入工具调用、本地知识库（RAG）、MCP，并提供命令行、网页和 API 三种入口，支持 Docker 部署。

## 功能

- 大模型多轮对话（OpenAI 兼容接口，示例使用 DeepSeek）
- Function Calling 与手写 Agent 循环
- 内置工具：当前时间、计算器、天气（示例）、读写文件、联网搜索（DeepSeek Search API）、本地知识库检索
- 本地 RAG：按段落切块 + TF-IDF 关键词检索
- 对话记忆持久化（`history.json`）
- 危险操作人工确认（命令行版）
- 三种入口：命令行 / Streamlit 网页 / FastAPI 接口
- MCP：作为客户端接入现成服务器（fetch、time），并自己实现了一个 MCP Server
- 框架版：基于 OpenAI Agents SDK
- Docker 容器化部署

## 技术栈

Python 3.11+ · openai · python-dotenv · requests · fastapi · uvicorn · streamlit · mcp · openai-agents · Docker

## 目录结构

```
myAIagent/
├── .env.example              # 环境变量模板（复制为 .env，填入自己的 Key）
├── .gitignore
├── requirements.txt          # 完整依赖
├── requirements-api.txt      # Docker / API 服务所需精简依赖
├── tools.py                  # 工具函数 + 工具说明书 + 执行器
├── rag.py                    # 本地知识库检索（TF-IDF）
├── history.py                # 对话历史持久化
├── knowledge/                # 知识库文档（.md / .txt）
├── agent_v3.py               # 命令行 Agent
├── app.py                    # Streamlit 网页界面
├── server.py                 # FastAPI 接口服务
├── test_api.py               # API 调用示例
├── agent_sdk.py              # OpenAI Agents SDK 版本
├── mcp_demo.py               # MCP 客户端演示
├── mcp_agent.py              # 使用 MCP 工具的 Agent
├── my_mcp_server.py          # 自己写的 MCP Server
├── test_my_server.py         # 测试自己的 MCP Server
├── Dockerfile
├── .dockerignore
└── README.md
```

## 快速开始

### 1. 安装依赖

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
```

### 2. 配置

复制 `.env.example` 为 `.env`，填入自己的配置：

```
API_KEY=你的API密钥
BASE_URL=https://api.deepseek.com
MODEL=deepseek-flash
```

### 3. 运行

```bash
python agent_v3.py                            # 命令行版
streamlit run app.py                          # 网页界面
uvicorn server:app --reload --port 8000       # API，文档在 http://localhost:8000/docs
python mcp_agent.py                           # MCP 版
```

### 4. Docker

```bash
docker build -t my-ai-agent .
docker run --rm -p 8000:8000 --env-file .env my-ai-agent
```

## 安全注意

- 不要把 `.env` 提交到仓库；`history.json` 可能包含聊天内容，已在 `.gitignore` 中忽略。
- `write_file` 等危险操作在命令行版需要人工确认。
- `server.py` 目前没有鉴权，仅适合本地学习；部署到公网前请增加 API Key 校验、HTTPS 和限流。