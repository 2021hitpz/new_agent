docker:
    1. podman-compose build 
    2. make dev-up  
local:
1. brew services start redis   # 一次性
  make local-up               # 启动
  make console-dev            # 前端（可选，Vite proxy 通用）
  make local-down             # 停止