FROM python:3.11-slim
WORKDIR /app

COPY pyproject.toml ./
COPY een /app/een
COPY wx-agent-misc-tool-server /app/wx-agent-misc-tool-server
COPY config /app/config

RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] httpx sqlalchemy[asyncio] aiosqlite \
    "redis[hiredis]" pydantic pydantic-settings pyyaml

WORKDIR /app/wx-agent-misc-tool-server
ENV PYTHONPATH=/app:/app/een
EXPOSE 38084

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "38084"]
