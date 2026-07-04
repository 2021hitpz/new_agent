#!/bin/bash
# 端到端集成测试脚本
set -e

AM=http://127.0.0.1:28080
SM=http://127.0.0.1:28081
WORKER=http://127.0.0.1:28082

echo "==> 1. 注册所有 Tool Servers + Worker"
curl -sS -X POST $AM/api/v1/tool-servers/register \
    -H 'Content-Type: application/json' \
    -d '{"url":"http://127.0.0.1:38083","name":"core"}'
echo ""
curl -sS -X POST $AM/api/v1/tool-servers/register \
    -H 'Content-Type: application/json' \
    -d '{"url":"http://127.0.0.1:38084","name":"misc"}'
echo ""
curl -sS -X POST $AM/api/v1/tool-servers/register \
    -H 'Content-Type: application/json' \
    -d '{"url":"http://127.0.0.1:38085","name":"integration"}'
echo ""
curl -sS -X POST $AM/api/v1/tool-servers/register \
    -H 'Content-Type: application/json' \
    -d '{"url":"http://127.0.0.1:38086","name":"skill-manager"}'
echo ""
curl -sS -X POST $AM/api/v1/worker/register \
    -H 'Content-Type: application/json' \
    -d '{"name":"local","worker_url":"http://127.0.0.1:28082","type":"local"}'
echo ""

echo ""
echo "==> 2. 同步默认配置（工具集 + system prompt）"
curl -sS -X POST $AM/api/v1/config/sync
echo ""

echo ""
echo "==> 3. 创建测试账号"
ACCOUNT_RESP=$(curl -sS -X POST $AM/api/v1/accounts \
    -H 'Content-Type: application/json' \
    -d '{"name":"test-account","default_worker_url":"http://127.0.0.1:28082"}')
echo "$ACCOUNT_RESP"
ACCOUNT_ID=$(echo "$ACCOUNT_RESP" | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")

echo ""
echo "==> 4. 创建 session"
SESSION_RESP=$(curl -sS -X POST $AM/api/v1/sessions \
    -H 'Content-Type: application/json' \
    -d "{\"account_id\":$ACCOUNT_ID}")
echo "$SESSION_RESP"
SESSION_KEY=$(echo "$SESSION_RESP" | python3 -c "import sys,json;print(json.load(sys.stdin)['key'])")
echo "Session Key: $SESSION_KEY"

echo ""
echo "==> 5. 查看注册的所有工具"
curl -sS $AM/api/v1/tool-registry | python3 -c "
import sys, json
data = json.load(sys.stdin)
tools = data.get('tools', [])
print(f'共注册 {len(tools)} 个工具:')
for t in tools:
    gk = f' [group: {t[\"group_key\"]}]' if t.get('group_key') else ''
    print(f'  - {t[\"tool_name\"]:30s} ({t[\"tool_type\"]}){gk}')
"

echo ""
echo "==> 6. 查看 session 当前状态"
curl -sS $AM/api/v1/sessions/$SESSION_KEY

echo ""
echo ""
echo "==> 7. 测试直接调用 Worker /fs/write 创建测试文件"
curl -sS -X POST $WORKER/fs/write \
    -H 'Content-Type: application/json' \
    -d '{"path":"hello.txt","content":"Hello from LoopAgent!\n这是测试文件。"}'
echo ""

echo ""
echo "==> 8. 测试直接调用 Worker /fs/list"
curl -sS "$WORKER/fs/list?path=." | python3 -c "
import sys, json
data = json.load(sys.stdin)
for e in data.get('entries', []):
    print(f'  {e[\"name\"]:30s} {e[\"size\"]} bytes')
"

echo ""
echo "==> 9. 直接通过 core-tool-server /tools/invoke 调用 ls 工具（不通过 LLM）"
curl -sS -X POST http://127.0.0.1:38083/tools/invoke \
    -H 'Content-Type: application/json' \
    -H "X-Session-Key: $SESSION_KEY" \
    -H "X-Worker-Url: http://127.0.0.1:28082" \
    -H "X-Call-Id: test-call-1" \
    -H "X-Run-Id: test-run-1" \
    -d '{"tool_name":"ls","arguments":{"path":"."}}'
echo ""
sleep 2

echo ""
echo "==> 10. 查看 session 收到的 tool-result 消息"
curl -sS $SM/api/v1/sessions/$SESSION_KEY/messages | python3 -c "
import sys, json
data = json.load(sys.stdin)
msgs = data.get('messages', [])
print(f'共 {len(msgs)} 条消息:')
for m in msgs:
    role = m['role']
    content = m.get('content', '') or ''
    print(f'  [{role}] {content[:200]}')
"

echo ""
echo "==> 11. 测试直接调用 exec 工具"
curl -sS -X POST http://127.0.0.1:38083/tools/invoke \
    -H 'Content-Type: application/json' \
    -H "X-Session-Key: $SESSION_KEY" \
    -H "X-Worker-Url: http://127.0.0.1:28082" \
    -H "X-Call-Id: test-call-2" \
    -H "X-Run-Id: test-run-2" \
    -d '{"tool_name":"exec","arguments":{"command":"echo Hello && pwd && date"}}'
echo ""
sleep 2

echo ""
echo "==> 12. 查看最终消息历史"
curl -sS $SM/api/v1/sessions/$SESSION_KEY/messages | python3 -c "
import sys, json
data = json.load(sys.stdin)
msgs = data.get('messages', [])
print(f'共 {len(msgs)} 条消息:')
for m in msgs:
    role = m['role']
    content = m.get('content', '') or ''
    print(f'  [{role}] {content[:300]}')
"

echo ""
echo "==> 端到端测试完成"
