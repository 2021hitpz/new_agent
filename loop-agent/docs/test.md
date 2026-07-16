docker:
    1. podman-compose build
    2. make dev-up
local:
1. brew services start redis   # 一次性
  make local-up               # 启动
  make console-dev            # 前端（可选，Vite proxy 通用）
  make local-down             # 停止
test:
  PYTHONPATH=een:. .venv/bin/python -m pytest een/tests/ -v   # 55 个测试
  .venv/bin/ruff check een/ loop-agent-*/                     # lint
  .venv/bin/python scripts/bench.py                           # eval 基准
verify:
  # 验证 trace 持久化
  curl http://127.0.0.1:28081/api/v1/sessions/<key>/traces
  # 验证 metrics
  curl http://127.0.0.1:28081/metrics
  # 验证就绪检查
  curl http://127.0.0.1:28081/readyz
  # 运行 eval
  curl -X POST http://127.0.0.1:28081/api/v1/eval/run \
    -H 'Content-Type: application/json' \
    -d '{"session_key":"<key>","expected_tool_calls":[],"max_rounds":5}'