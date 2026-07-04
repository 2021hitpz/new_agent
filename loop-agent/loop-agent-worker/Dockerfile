FROM python:3.11-slim
WORKDIR /app

# 安装依赖（een SDK 需要 httpx/sqlalchemy/redis/pydantic 等）
COPY pyproject.toml ./
COPY een /app/een
COPY loop-agent-worker /app/loop-agent-worker

RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] httpx sqlalchemy[asyncio] aiosqlite \
    "redis[hiredis]" pydantic pydantic-settings pyyaml

WORKDIR /app/loop-agent-worker
ENV PYTHONPATH=/app
ENV WORKER_WORKSPACE=/workspace
EXPOSE 28082

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "28082"]
