# AI Agent 学习项目

从零开始做的一个 AI Agent 项目：多轮对话、工具调用、知识库 RAG、多 Agent 分诊、网页与 API、Docker 部署、CI/CD。

![CI](https://github.com/newuserfxy/my-ai-agent/actions/workflows/ci.yml/badge.svg)
![Deploy](https://github.com/newuserfxy/my-ai-agent/actions/workflows/deploy.yml/badge.svg)

## 在线体验

- 网页聊天：https://8.138.116.181.sslip.io/ui/
- 接口文档：https://8.138.116.181.sslip.io/docs
- 健康检查：https://8.138.116.181.sslip.io/health

> `/chat`、`/ask` 等接口需要在请求头带上 `x-api-key: <SERVER_TOKEN>`。

## 功能

- 大模型多轮对话（OpenAI 兼容接口，示例使用 DeepSeek）
- 手写 Agent 循环 + Function Calling
- 工具：时间、计算器、天气、读写文件、联网搜索、知识库检索
- 知识库 RAG：按段落切块 + 混合检索（向量 + TF-IDF）
- 网页上传 `.md` / `.txt` 文档进知识库
- 多 Agent：接待员分诊 + 专家（docs / web / calc / general）
- 会话记忆存 SQLite（容器重启不丢）
- 网页（Streamlit / 原生 HTML）、FastAPI 接口
- Key 鉴权（401）+ 限流（429）
- 请求日志 + `/stats` 统计
- Docker 部署 + Caddy 自动 HTTPS
- GitHub Actions：CI（pytest + docker build）+ 自动部署（push 即上线）

## 架构

```
用户 / 客户端
   │  https://8.138.116.181.sslip.io
   ▼
Caddy (443, 自动 HTTPS)
   │  反向代理
   ▼
127.0.0.1:8000  Docker 容器里的 FastAPI
   ├─ /health          公开
   ├─ /chat            单 Agent（带工具 + 记忆）
   ├─ /ask             多 Agent 分诊（docs / web / calc / general）
   ├─ /knowledge/*     知识库上传 / 列表 / 删除
   ├─ /ask/sessions    会话列表 / 读取 / 删除
   └─ /stats           请求统计
         │
         ├─ guard：x-api-key 鉴权 + 每分钟限流
         ├─ route 分诊 → run_specialist 专家循环 → 工具
         └─ db.py（SQLite）+ knowledge/（挂载卷）
```

## 目录结构

```
myAIagent/
├── .github/workflows/
│   ├── ci.yml                # 测试 + docker build
│   └── deploy.yml            # push 后自动 SSH 部署
├── frontend/index.html       # 网页聊天界面（/ui/）
├── knowledge/                # 知识库文档（.md / .txt）
├── tests/                    # pytest 测试
├── tools.py                  # 工具函数 + schema + 执行器
├── rag.py                    # 切块 + TF-IDF 关键词检索
├── rag_vector.py             # 向量检索（embedding）
├── rag_hybrid.py             # 混合检索（向量 + 关键词）
├── db.py                     # SQLite 持久化（会话记忆）
├── history.py                # 命令行版历史持久化
├── multi_agent.py            # 接待员分诊 + 专家
├── agent_v3.py               # 命令行 Agent
├── app.py                    # Streamlit 网页
├── server.py                 # FastAPI 服务（主入口）
├── Dockerfile / .dockerignore
├── requirements.txt / requirements-api.txt
├── .env.example
└── README.md
```

## 快速开始（本地）

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt

# 复制 .env.example 为 .env，填入 API_KEY 等
python agent_v3.py                # 命令行
streamlit run app.py              # Streamlit 网页
uvicorn server:app --reload --port 8000   # API，文档 /docs
```

## 接口

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/health` | 健康检查 | 否 |
| POST | `/chat` | 单 Agent 对话（`message`, `session_id?`） | 是 |
| DELETE | `/sessions/{session_id}` | 删除 /chat 会话 | 是 |
| POST | `/ask` | 多 Agent 分诊（`message`, `session_id?`） | 是 |
| GET | `/ask/sessions` | /ask 会话列表 | 是 |
| GET | `/ask/sessions/{session_id}` | 读某会话对话 | 是 |
| DELETE | `/ask/sessions/{session_id}` | 删一个 /ask 会话 | 是 |
| DELETE | `/ask/sessions` | 清空所有 /ask 会话 | 是 |
| GET | `/knowledge/files` | 知识库文件列表 | 是 |
| POST | `/knowledge/upload` | 上传 .md/.txt（multipart，字段名 `file`） | 是 |
| DELETE | `/knowledge/files/{name}` | 删除知识库文件 | 是 |
| GET | `/stats` | 请求统计 | 是 |
| GET | `/ui/` | 网页聊天界面 | 否 |

鉴权方式：请求头 `x-api-key: <SERVER_TOKEN>`。

## 环境变量

| 变量 | 说明 |
|---|---|
| `API_KEY` | 大模型 API Key（DeepSeek） |
| `BASE_URL` | 接口地址，如 `https://api.deepseek.com` |
| `MODEL` | 模型名，如 `deepseek-flash` |
| `EMBED_API_KEY` | embedding 服务 Key（硅基流动） |
| `EMBED_BASE_URL` | 如 `https://api.siliconflow.cn/v1` |
| `EMBED_MODEL` | 如 `BAAI/bge-m3` |
| `SERVER_TOKEN` | 本服务的门禁卡（请求头 x-api-key） |
| `RATE_LIMIT` | 每分钟允许的请求数（默认 20） |
| `DB_PATH` | SQLite 路径（默认 `data/sessions.db`） |

## 部署（服务器）

```bash
# 服务器上
cd ~/my-ai-agent
docker build -t my-ai-agent .

docker run -d --name agent-api --restart unless-stopped \
  -p 127.0.0.1:8000:8000 --env-file .env \
  -v ~/my-ai-agent-data:/app/data \
  -v ~/my-ai-agent-knowledge:/app/knowledge \
  my-ai-agent
```

Caddy（`/etc/caddy/Caddyfile`，自动 HTTPS）：

```
8.138.116.181.sslip.io {
    reverse_proxy 127.0.0.1:8000
}
```

## 测试

```bash
pip install pytest
python -m pytest -q
```

## CI / CD

- push 到 `main` → **CI**：pytest + docker build + 冒烟测试
- CI 通过后 → **Deploy**：经 SSH 到服务器 `git pull` → `docker build` → 重启容器
- 需要的 Secrets：`SSH_HOST`、`SSH_USER`、`SSH_PRIVATE_KEY`

## 安全注意

- `.env`、`deploy_key` 不进仓库；生产环境请定期轮换 Key
- `SERVER_TOKEN` 等同于钱包钥匙，别外传
- 服务器防火墙只开 22 / 80 / 443，**8000 不对外**
- 会话 / 知识库存内存 + SQLite（单机学习用途）；生产可换 Postgres / Redis

## License

MIT