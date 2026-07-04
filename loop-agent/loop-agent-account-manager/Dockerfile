FROM python:3.11-slim
WORKDIR /app

# 安装依赖
COPY pyproject.toml ./
COPY een /app/een
COPY loop-agent-account-manager /app/loop-agent-account-manager
COPY config /app/config

RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] httpx sqlalchemy[asyncio] aiosqlite \
    "redis[hiredis]" pydantic pydantic-settings pyyaml

WORKDIR /app/loop-agent-account-manager
ENV PYTHONPATH=/app:/app/een
ENV WORKER_WORKSPACE=/workspace
EXPOSE 28080

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "28080"]
