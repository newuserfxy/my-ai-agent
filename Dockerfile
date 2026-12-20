FROM python:3.11.5-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 先装依赖（依赖不变时，下次构建会复用缓存，很快）
COPY requirements-api.txt .
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple -r requirements-api.txt

# 再拷项目代码（knowledge/ 也会被拷进去）
COPY . .

EXPOSE 8000

# 注意 host 必须是 0.0.0.0，否则宿主机访问不到容器里的服务
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]