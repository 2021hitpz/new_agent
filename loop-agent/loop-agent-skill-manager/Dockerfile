FROM python:3.11-slim
WORKDIR /app

COPY pyproject.toml ./
COPY een /app/een
COPY loop-agent-skill-manager /app/loop-agent-skill-manager
COPY config /app/config

RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] httpx sqlalchemy[asyncio] aiosqlite \
    "redis[hiredis]" pydantic pydantic-settings pyyaml

WORKDIR /app/loop-agent-skill-manager
ENV PYTHONPATH=/app:/app/een
EXPOSE 38086

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "38086"]
