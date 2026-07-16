# SSE 事件协议规范

## 连接端点

```
GET /api-am/api/v1/sessions/{key}/events
```

> **重要**: SSE 端点在 **Account Manager (28080)**，不在 Session Manager。
> 开发环境通过 Vite proxy，实际 URL 为 `/api-am/api/v1/sessions/{key}/events`。

## 响应头

```
Content-Type: text/event-stream
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no
```

## 事件类型

共 8 种事件类型。**只有 `hello` 是命名事件**（`event: hello`），其余 7 种为默认 message 事件，
前端需 `JSON.parse(data)` 后按 `type` 字段分发。

### 1. hello（命名事件）

连接建立时发送。

```
event: hello
data: {"type":"hello","session_key":"<key>"}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"hello"` | 事件类型 |
| session_key | string | 会话 key |

**前端处理**: `sseState = 'connected'`

### 2. round_start

LLM 轮次开始。

```
data: {"type":"round_start","run_id":"<id>","tools":["fs.read","process.exec"]}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"round_start"` | 事件类型 |
| run_id | string | 轮次 ID |
| tools | string[] | 本轮可用工具列表 |

**前端处理**: `sessionStatus = 'running'`，清空 `streamingText` / `streamingThinking`，记录 `currentRunId`

### 3. text_delta

LLM 文本增量（流式输出）。

```
data: {"type":"text_delta","content":"你好","run_id":"<id>"}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"text_delta"` | 事件类型 |
| content | string | 增量文本 |
| run_id | string | 轮次 ID |

**前端处理**: `streamingText += content`

### 4. thinking_delta

LLM 思考过程增量（reasoning model）。

```
data: {"type":"thinking_delta","content":"让我想想...","run_id":"<id>"}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"thinking_delta"` | 事件类型 |
| content | string | 增量思考文本 |
| run_id | string | 轮次 ID |

**前端处理**: `streamingThinking += content`

### 5. assistant_message

assistant 消息完成（一轮 LLM 输出结束）。

```
data: {"type":"assistant_message","content":"你好！有什么可以帮你的？","tool_calls":[],"run_id":"<id>"}
```

带工具调用的例子：

```
data: {"type":"assistant_message","content":null,"tool_calls":[{"id":"call_1","type":"function","function":{"name":"fs.read","arguments":"{\"path\":\"/tmp/test.txt\"}"}}],"run_id":"<id>"}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"assistant_message"` | 事件类型 |
| content | string\|null | 消息内容（可能为 null，仅有 tool_calls） |
| tool_calls | ToolCall[] | 工具调用列表（空数组表示无工具调用） |
| run_id | string | 轮次 ID |

ToolCall 结构：
```typescript
{
  id: string;           // 调用 ID
  type: "function";
  function: {
    name: string;       // 工具名
    arguments: string;  // JSON 字符串形式的参数
  }
}
```

**前端处理**:
1. 将 `streamingText` 作为正式 assistant 消息追加到 `messages`（如果 content 非空）
2. 清空 `streamingText` / `streamingThinking`
3. 若 `tool_calls.length > 0` → `sessionStatus = 'waiting'`
4. 若 `tool_calls.length === 0` → `sessionStatus = 'idle'`

### 6. round_done

LLM 轮次完成。

```
data: {"type":"round_done","run_id":"<id>","usage":{"prompt_tokens":100,"completion_tokens":50,"total_tokens":150}}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"round_done"` | 事件类型 |
| run_id | string | 轮次 ID |
| usage | object\|undefined | Token 用量（可选） |

usage 结构：
```typescript
{
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}
```

**前端处理**: `lastUsage = usage`

### 7. error

错误事件。

```
data: {"type":"error","error":"LLM 调用超时","run_id":"<id>"}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"error"` | 事件类型 |
| error | string | 错误信息 |
| run_id | string | 轮次 ID |

**前端处理**: `lastError = error`，`sessionStatus = 'idle'`，清空流式状态

### 8. compaction

历史压缩事件（消息历史过长时触发）。

```
data: {"type":"compaction","summary":"之前的对话摘要...","tokens_before":50000}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | `"compaction"` | 事件类型 |
| summary | string | 压缩摘要 |
| tokens_before | number | 压缩前的 token 数 |

**前端处理**: 在 `messages` 中插入压缩标记 banner，调用 `loadMessages()` 重新加载消息列表

## 前端事件处理状态机

```
                    ┌──────────────────────────────────────┐
                    │                                      │
                    ▼                                      │
  disconnected ──→ connecting ──→ connected (hello)        │
       │                │                  │               │
       │                │                  ├──→ running (round_start)
       │                │                  │       │       │
       │                │                  │       ├──→ text_delta (累积)
       │                │                  │       ├──→ thinking_delta (累积)
       │                │                  │       ├──→ assistant_message
       │                │                  │       │       ├──→ waiting (有 tool_calls)
       │                │                  │       │       └──→ idle (无 tool_calls)
       │                │                  │       ├──→ round_done (记录 usage)
       │                │                  │       └──→ error → idle
       │                │                  │               │
       │                │                  │               ▼
       │                │                  │          下一轮 round_start
       │                │                  │
       │                │                  └──→ compaction (重新加载消息)
       │                │
       │                └──→ onerror → 指数退避重连 → connecting
       │
       └──→ 手动断开
```

### SSE 连接状态 (sseState)

| 状态 | 说明 | 触发条件 |
|------|------|---------|
| disconnected | 未连接 | 初始 / 手动断开 |
| connecting | 连接中 | `new EventSource()` 创建后 |
| connected | 已连接 | 收到 `hello` 事件 |

### Session 运行状态 (sessionStatus)

| 状态 | 说明 | 触发条件 |
|------|------|---------|
| idle | 空闲 | `assistant_message` 无 tool_calls / `error` |
| running | LLM 推理中 | `round_start` |
| waiting | 等待工具结果 | `assistant_message` 有 tool_calls |

## 重连策略

```
指数退避: 1s → 2s → 4s → 8s → 16s → 30s（上限）
```

```typescript
const RECONNECT_DELAYS = [1000, 2000, 4000, 8000, 16000, 30000];
let reconnectAttempt = 0;

eventSource.onerror = () => {
  eventSource.close();
  sseState = 'disconnected';

  if (reconnectAttempt < RECONNECT_DELAYS.length) {
    const delay = RECONNECT_DELAYS[reconnectAttempt++];
    setTimeout(() => {
      sseState = 'connecting';
      connect();  // 重新创建 EventSource
    }, delay);
  }
};
```

### 重连后消息对齐

重连成功（收到 `hello`）后，调用 `loadMessages()` 重新加载消息列表，
确保断线期间的消息不丢失：

```typescript
eventSource.addEventListener('hello', () => {
  sseState = 'connected';
  reconnectAttempt = 0;
  loadMessages();  // 重新对齐消息
});
```

## EventSource 限制与鉴权

> EventSource 不支持自定义 header（无法传 Authorization）。
> 如需鉴权，使用 query parameter: `?token=xxx`。

LoopAgent 已通过 `AuthMiddleware`（`een/sdk/security/middleware.py`）实现 API Key 鉴权。
当 `LOOP_AGENT_API_KEYS` 环境变量非空时启用鉴权，为空时跳过（开发模式）。

**SSE 端点的鉴权策略**：
- EventSource 无法发送 `Authorization` / `X-API-Key` header
- 生产环境推荐：在前端代理层（Nginx/Vite）注入 API Key header
- 或将 SSE 路径加入 `PUBLIC_PATHS` 跳过鉴权（需评估安全影响）
- `/health`、`/readyz`、`/metrics` 等公开路径已自动跳过鉴权

## UI 状态映射

| sessionStatus | sseState | 输入框 | 状态栏显示 |
|--------------|----------|--------|-----------|
| idle | connected | 可用 | "空闲" + 绿色 |
| running | connected | 禁用 | "运行中..." + 蓝色动画 |
| waiting | connected | 禁用 | "等待工具结果" + 橙色 |
| any | connecting | 禁用 | "连接中..." + 黄色 |
| any | disconnected | 禁用 | "连接断开" + 红色 |
