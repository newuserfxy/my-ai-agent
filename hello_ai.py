import os
from openai import OpenAI
from dotenv import load_dotenv

# 1. 读取 .env 里的配置
load_dotenv()

# 2. 创建客户端（指向哪个平台由 BASE_URL 决定）
client = OpenAI(
    api_key=os.getenv("API_KEY"),
    base_url=os.getenv("BASE_URL"),
)

# 3. 发一次请求
resp = client.chat.completions.create(
    model=os.getenv("MODEL", "deepseek-chat"),
    messages=[
        {"role": "system", "content": "你是一个耐心的中文助手。"},
        {"role": "user", "content": "用三句话解释什么是 AI Agent。"},
    ],
)

# 4. 打印回答
print(resp.choices[0].message.content)