## 一、Agent Loop介绍

Agent Loop 是一个**循环结构**，它让 LLM（大语言模型）能够通过**反复调用外部工具**来完成复杂任务。

 没有 Agent Loop 时，LLM 只能回答一个问题、输出一段文字。有了 Agent Loop 后，LLM 可以：

1. 分析用户的需求

2. 调用工具获取信息或执行操作

3. 根据工具返回的结果继续推理

4. 重复 2-3 直到任务完成

5. 输出最终答案 这个过程叫做 **ReAct（Reasoning + Acting）模式**。

```plain
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│  ① User sends message                                       │
│     │                                                       │
│     ▼                                                       │
│  ② Load context (history + system prompt + tools)           │
│     │                                                       │
│     ▼                                                       │
│  ③ Call LLM with streaming                                  │
│     │                                                       │
│     ├── LLM returns text only ──→ ⑦ Done (final message)    │
│     │                                                       │
│     └── LLM returns tool_calls                              │
│          │                                                  │
│          ▼                                                  │
│        ④ Execute tool calls (parallel or sequential)        │
│          │                                                  │
│          ▼                                                  │
│        ⑤ Collect tool results, append to context            │
│          │                                                  │
│          ▼                                                  │
│        ⑥ Context overflow? → Compaction                    │
│          │                                                  │
│          └──→ Go back to ③ (next LLM call)                  │
│                                                             │
│  ⑦ LLM returns final text (no tool_calls) → End             │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```
**7 个步骤干什么**：
|步骤|干什么|
|:----|:----|
|① 接收消息|用户发来的消息存下来，准备启动循环|
|② 加载上下文|拼装 LLM 需要的输入（历史 + 系统提示 + 可用工具）|
|③ 调用 LLM|流式调用 LLM API，接收文本和工具调用|
|④ 执行工具|找到对应的工具函数，执行它|
|⑤ 收集结果|把工具返回值追加到对话历史|
|⑥ 压缩上下文|如果历史太长，压缩旧消息防止超限|
|⑦ 循环终止|LLM 不再调用工具时，输出最终消息并结束|

### 伪代码

```python
async def agent_loop(session, user_message):
    # ① 接收用户消息
    context.append(user_message)
    while True:
        # ② 加载上下文
        history = load_history(session)
        tools = resolve_tools(session)
        system_prompt = build_system_prompt(session)
        # ③ 调用 LLM（流式）
        response = await llm.stream(
            system=system_prompt,
            messages=history,
            tools=tools,
        )
        # 收集流式响应
        assistant_text = ""
        tool_calls = []
        async for event in response.stream:
            if event.type == "text_delta":
                assistant_text += event.content
                yield event  # 流式推送给客户端
            elif event.type == "tool_call":
                tool_calls.append(event)
        # 保存助手消息
        save_message(session, role="assistant",
                     content=assistant_text, tool_calls=tool_calls)
        # ⑦ 没有工具调用 → 结束
        if not tool_calls:
            break
        # ④ 执行工具
        results = await execute_tools(tool_calls)
        # ⑤ 追加工具结果到上下文
        for result in results:
            save_message(session, role="tool_result", content=result)
        # ⑥ 检查上下文溢出
        if is_overflow(context):
            await compact_context(session)
    # 最终状态
    set_session_status(session, "idle")
```
**这就是所有 Agent Loop 的骨架。** 不管是 OpenCode、OpenClaw 还是 LoopAgent，底层都是这个结构。差异只在于具体实现方法。

### 一个完整的运行示例

用户提问："东京和纽约现在的天气怎么样？温度差多少？"

```plain
=== Step 1 ===
[LLM 思考] 用户问两个城市的天气，需要调用工具
[LLM 输出] tool_call: get_weather({ city: "Tokyo" })
            tool_call: get_weather({ city: "New York" })
[Tool 执行] get_weather("Tokyo")   → "22°C, Sunny"
[Tool 执行] get_weather("New York") → "15°C, Cloudy"
[结果追加] context.append(tool_result: "22°C, Sunny")
           context.append(tool_result: "15°C, Cloudy")
=== Step 2 ===
[LLM 思考] 已获得两个城市的天气数据，可以回答了
           22 - 15 = 7°C
[LLM 输出] "东京现在22度，晴天；纽约15度，多云。温差是7°C。"
[无 tool_call → 循环结束]

---
```


## 二、具体实现对比

我们用AI分析了OpenCode、OpenClaw和LoopAgent三个项目的具体实现方式。虽然骨架相同，但三个项目在**循环的载体**上有关键区别：

#### **OpenCode — 进程内，Vercel AI SDK 驱动**

```plain
runLoop() [while(true)]
  │
  ├─ streamText() ← AI SDK 函数
  │   ├─ LLM API 请求
  │   ├─ 解析 tool_call
  │   ├─ 自动调用 tool.execute()  ← AI SDK 内部执行工具
  │   ├─ 返回 tool-result 事件
  │   └─ 返回 finish-step 事件
  │
  ├─ 如果 finishReason === "tool-calls" → continue
  └─ 如果 finishReason === "stop"       → break
```
**特点**：Vercel AI SDK 在一次 `streamText()` 中自动执行工具并返回结果，
 但**不会自动发起下一轮 LLM 调用**。外层 `while(true)` 控制是否继续。

#### 

#### OpenClaw — 进程内，手动双层循环实现（PI Agent）

```plain
runLoop() [双层 while]
  │
  ├─ while(true) 外层 ─────────────────────────┐
  │   │                                         │
  │   ├─ while(hasToolCalls) 内层               │
  │   │   ├─ streamAssistantResponse()  ← LLM  │
  │   │   ├─ extract tool_calls                │
  │   │   ├─ executeToolCalls() ← Promise.all  │
  │   │   ├─ context.push(results)             │
  │   │   └─ 继续？ → stopReason === "toolUse" │
  │   │                                        │
  │   ├─ drain follow-ups → continue ──────────┘
  │   └─ no follow-ups → break
```
**特点**：完全手动管理。每一轮 LLM 调用、工具执行、结果追加都是显式代码。
 支持 follow-up 消息队列和 8 层策略管线。


#### LoopAgent — 跨服务，HTTP 回调驱动

```plain
launch_llm_round()
  ├─ 调 LLM (SSE) 
  ├─ session 状态 → "running"
  ├─ 收到 tool_calls
  ├─ spawn(dispatch_tool) ← fire-and-forget，函数立即返回
  └─ session 状态 → "waiting"
       │
       │  ★ session-manager 进程空闲，没有 while 在等待
       │  ★ Worker 在另一个容器/进程中执行命令
       │
       ▼
POST /tool-result  ← 外部 HTTP 回调
  ├─ 保存工具结果
  ├─ if 所有工具完成 → launch_llm_round()  ← 新一轮从这里开始
  └─ session 状态 → "running"
```
**特点**：循环的"回去"不是 `while` 或 `goto`，而是**下一次 HTTP 请求**。
 控制权在工具执行期间完全释放，由外部回调驱动。


### 核心差异一览

||OpenCode|OpenClaw|LoopAgent|
|:----|:----|:----|:----|
|**循环载体**|AI SDK + 外层 while|手写双层 while|HTTP 回调链|
|**工具执行**|AI SDK 自动调用 execute()|手动 Promise.all|跨服务 HTTP|
|**工具执行期间**|占用 Effect fiber|占用 Promise 栈|**进程完全空闲**|
|**适用场景**|本地开发工具|多平台 AI 助手|企业多租户平台|

## 最小可运行实现（Python）

50 行代码，零依赖，完整演示 Agent Loop 的 7 个步骤：

```python
import httpx, json
LLM_ENDPOINT = "https://api.openai.com/v1/chat/completions"
MODEL = "gpt-4o"
def get_weather(location: str) -> str:
    return f"{location}：晴，25°C"
TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "获取指定城市的天气",
        "parameters": {
            "type": "object",
            "properties": {"location": {"type": "string", "description": "城市名"}},
            "required": ["location"],
        },
    }
}]
TOOL_MAP = {"get_weather": get_weather}
def agent_loop(messages: list[dict]):
    while True:
        # ②③: 调用 LLM
        response = call_llm(messages)
        assistant_msg = response["choices"][0]["message"]
        messages.append(assistant_msg)
        # ⑦: 没有工具调用 → 结束
        tool_calls = assistant_msg.get("tool_calls", [])
        if not tool_calls:
            print(f"Assistant: {assistant_msg['content']}")
            return
        # ④⑤: 执行每个工具，追加结果
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = json.loads(tc["function"]["arguments"])
            print(f"  Tool: {fn_name}({fn_args})")
            result = TOOL_MAP[fn_name](**fn_args)
            print(f"  Result: {result}")
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
def call_llm(messages):
    return httpx.post(LLM_ENDPOINT, json={"model": MODEL, "messages": messages, "tools": TOOLS},
                      headers={"Authorization": f"Bearer {API_KEY}"}, timeout=120).json()
agent_loop([{"role": "user", "content": "北京和上海的天气怎么样？"}])
```
**输出**：
```plain
  Tool: get_weather({'location': '北京'})
  Result: 北京：晴，25°C
  Tool: get_weather({'location': '上海'})
  Result: 上海：晴，25°C
Assistant: 北京和上海今天都是晴天，25度。
```
在此基础上可以逐步添加的基本功能以作为一个健壮的Agent应用，包括：流式输出、工具并行执行、上下文压缩、 错误重试、工具动态注册、权限控制、中止支持，等等。


# LoopAgent Loop：跨服务回调驱动的完整流程

## 核心

LoopAgent 的每个服务都是**无状态的**。所有持久状态（会话、消息、工具注册、环境变量、展开状态）存储在 **MySQL** 中；所有运行时协调（锁、计数器、事件流、超时追踪）存储在 **Redis** 中。

这意味着：

* 任何服务实例都可以被**随时替换**

* 可以通过增加实例数量来**水平扩展**任何服务

* 一个实例崩溃**不会丢失任何状态**（另一个实例可以恢复）

OpenCode / OpenClaw 的所有状态都存在于**单个进程的内存 / 本地文件**中，无法做到以上任何一点。


---

## ① 接收消息

### 通用职责

将用户输入持久化、入队、并启动 / 恢复 agent loop。

### OpenCode / OpenClaw 怎么做

**OpenCode** — 内存 + SQLite：

```plain
用户消息 → MessageV2.create() → 写入 SQLite
         → SessionV1.updateMessage() → 发布事件给 TUI
         → loop() → SessionRunState.ensureRunning()
```
消息写入本地 SQLite 文件。`ensureRunning()` 使用 Effect 的 `Runner<A>` 状态机确保每 session 只有一个 fiber 在跑。**状态全在进程内**：如果进程崩溃，未写入 SQLite 的消息丢失，fiber 状态消失。
**OpenClaw** — 内存队列：

```plain
用户消息 → PendingMessageQueue.push()
         → runEmbeddedAgent() 启动 runLoop
```
消息存储在 `AgentState.messages` 内存列表中。队列是 `PendingMessageQueue`（内存数组）。**进程崩溃 = 所有未持久化的消息丢失**。
### LoopAgent 怎么做

```plain
POST /api/v1/sessions/{key}/send
  │
  ├─ enqueue_pending(key, message, source="send")
  │   └─ MySQL: INSERT INTO pending_messages (status="pending")
  │
  └─ launch_llm_round(session_key=key)
      ├─ try_acquire_session(key)
      │   └─ Redis: SETNX "session:lock:{key}" TTL=300s
      │      └─ 获取锁失败 → 返回 status="busy"，消息留在队列中
      │
      ├─ drain_all_pending(key)
      │   └─ MySQL: UPDATE pending_messages SET status="done" WHERE session_key=key
      │      └─ 原子消费所有 pending 消息
      │
      └─ spawn(_run_and_cleanup(...))
          └─ 在后台 task group 中执行 LLM 调用
```
源码：`loop-agent-session-manager/app/api/chat.py:70-91`（send 端点）、`app/services/runner.py:173-246`（launch_llm_round）。
**关键区别**：

* 消息先写入 **MySQL**（`pending_messages` 表），即使 session-manager 崩溃消息也不丢失

* 分布式锁通过 **Redis SETNX** 实现，多 pod 部署时只有一个实例能处理该 session

* `drain_all_pending()` 是**原子操作**：一次性消费所有 pending 消息，避免并发竞争

### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|进程崩溃 → 消息丢失|MySQL 持久化 pending_messages|
|多实例并发处理同一 session → 竞态|Redis SETNX 分布式锁|
|无法水平扩展|无状态 session-manager，锁在 Redis 中|


---

## ② 加载上下文

### 通用职责

组装 LLM 需要的完整输入：系统提示词 + 对话历史 + 可用工具列表。

### OpenCode / OpenClaw 怎么做

**OpenCode** — 进程内注册表：

```plain
history = MessageV2.filterCompactedEffect(sessionID)  ← SQLite 查询
tools   = SessionTools.resolve(sessionID)
          ├─ ToolRegistry.tools()           ← 内存 Map
          ├─ filter by agent/model/perm     ← 内存过滤
          └─ + resolveMcpTools(sessionID)   ← MCP 协议发现
```
工具注册表是进程内的 `Map<string, Tool>`。MCP 工具通过进程内 MCP 客户端发现。**添加新工具需要重启进程或依赖 MCP 的 ToolListChanged 通知**。
**OpenClaw** — 每次重试重建：

```plain
tools = createOpenClawCodingTools()  ← 9 步管线，每次 run attempt 重建
        ├─ base coding tools
        ├─ shell tools
        ├─ plugin tools
        └─ 8 层策略过滤
```
工具在每次 run attempt 开始时从零构建。策略过滤（profile → global → agent → group → sender → sandbox → subagent → inherited）是进程内的函数调用链。
### LoopAgent 怎么做

```plain
resolve_instructions(session_key)
  └─ MySQL: SELECT * FROM system_prompt_blocks WHERE session_key=? ORDER BY priority

build_tool_defs_for_session(tool_names)
  └─ MySQL: SELECT * FROM tool_registry WHERE tool_name IN (...)
     └─ 无缓存，每次从 DB 读取

init_expansions(db, session_key, expander)
  └─ MySQL: SELECT * FROM session_tool_expansions WHERE session_key=?

expander.filter(expansions)
  └─ 根据 DB 中的展开状态过滤可见工具

load_history(session_key)
  └─ MySQL: SELECT * FROM messages WHERE session_key=? AND seq > cutoff_seq ORDER BY seq
     └─ 自动跳过 compaction 点之前的消息
```
源码：`runner.py:217-233`。
**工具注册是动态的、跨服务的**：

```plain
工具服务器启动
  └─ POST /api/v1/tool-servers/register
      └─ account-manager 收到请求
          ├─ GET {server_url}/tools/manifest    ← HTTP 拉取工具清单
          ├─ 检测 tool_name 冲突
          └─ MySQL: UPSERT tool_registry
              └─ 下一次 launch_llm_round() 自动从 DB 读取新工具
```
源码：`loop-agent-account-manager/app/api/tool_servers.py`。
**关键区别**：

* 工具列表来自 **MySQL**`tool_registry`**表**，不是进程内注册表

* 添加新工具服务器 = 发一个 HTTP POST，**无需重启任何服务**

* 工具服务器的注册信息（`server_url`、`parameters` JSON Schema）存储在 DB 中

* 历史加载是 **compaction-aware** 的：`cutoff_seq` 标记压缩点，只加载其后的消息

### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|工具是编译时/启动时绑定的|运行时通过 HTTP 自注册，写入 DB|
|添加工具需要重启|POST /register 即生效，下一轮 LLM 自动发现|
|工具必须在本进程内|工具服务器可以是任意语言、任意机器|
|无法动态调整工具集|DB 驱动，每次 LLM 调用重新读取|


---

## ③ 调用 LLM

### 通用职责

向 LLM API 发起请求，流式接收响应（文本 + 推理 + 工具调用）。

### OpenCode / OpenClaw 怎么做

**OpenCode** — AI SDK `streamText()`：

```typescript
const result = streamText({ model, messages, tools })
// AI SDK 内部：HTTP POST → SSE → 解析事件 → 自动执行工具
// 全部在一个 async 函数调用中完成
```
**OpenClaw** — 自定义 EventStream：
```typescript
const eventStream = config.streamAssistantResponse({ messages, tools, model })
for await (const event of eventStream) { ... }
// 自行管理 HTTP 连接和 SSE 解析
```
两者都是**进程内的 HTTP/SSE 连接**，占用当前线程/fiber 直到 LLM 响应完成。
### LoopAgent 怎么做

```python
# runner.py:322-384
client = state.http_client()
stream = ai_chat_completions_stream(client, ai_config, messages, **extra_kwargs)

async for r in stream:
    chunk = r.ok
    for choice in chunk.choices:
        delta = choice.delta
        if delta.content:
            # 文本增量 → Redis Pub/Sub → SSE 到前端
            await rc.publish_event(session_key, {"type": "text_delta", "content": delta.content})
        if delta.reasoning_content:
            # 思考增量 → Redis Pub/Sub
            await rc.publish_event(session_key, {"type": "thinking_delta", ...})
        if delta.tool_calls:
            # 工具调用 → 累积参数（不会立即执行！）
            acc.arguments += tc.function.arguments
```
**关键区别**：
* LLM 的 SSE 流在 session-manager 进程中消费，但工具调用**不会在这里执行**

* 流式事件通过 **Redis Pub/Sub** 广播

* 出口服务（account-manager）订阅 Redis 频道接收事件，转为SSE接口，不同pod完全相等

* 多个 Console 实例可以同时订阅同一个 session 的事件

**流式输出链路**：

```plain
LLM API ──SSE──→ session-manager ──Redis PUBLISH──→ SSE endpoint ──SSE──→ Console (浏览器)
                   runner.py:344      redis_client        chat.py subscribe
```
### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|SSE 连接占用进程端口|Redis Pub/Sub 解耦，多订阅者|
|单客户端只能单路推送|多个 Console 实例可同时订阅|
|LLM 流必须在处理进程内消费|事件通过 Redis 广播，任意消费者可接入|


---

## ④ 执行工具

### 通用职责

解析 LLM 返回的 tool_call，找到对应工具并执行。

**这是 LoopAgent 与单进程方案差异最大的步骤。**

### OpenCode / OpenClaw 怎么做

**进程内函数调用**：

```plain
LLM 返回 tool_call("exec", {command: "ls -la"})
  │
  ▼
同一进程内的 tool.execute() 函数
  │
  ├─ OpenCode: Effect.gen(function*() { yield* execTool(args) })
  ├─ OpenClaw: await tool.execute(id, args, signal)
  │
  ▼
结果直接返回给调用栈中的 LLM 处理逻辑
```
工具是**同进程中的 TypeScript 函数**。`exec` 工具在同一个 Node.js 进程中 spawn 子进程。`read` 工具在同一个进程中读本地文件系统。
**问题**：

* 工具执行占用进程资源（CPU、内存、文件描述符）

* 一个工具崩溃可能影响整个进程

* 无法为不同会话提供隔离的文件系统

* 无法独立扩缩工具执行能力

* 扩展原生非MCP工具必须要写插件

### LoopAgent 怎么做

**跨服务 HTTP 链路，fire-and-forget**：

```plain
session-manager: runner.py:468
  │
  ├─ dispatch_tool(tool_name, arguments, session_key, run_id)
  │   │
  │   ├─ 从 MySQL tool_registry 查找工具的 server_url
  │   │   executor.py:34-38
  │   │
  │   ├─ Redis: SET "pending:{session}:{call_id}" TTL=120s
  │   │   executor.py:52-65   ← 超时追踪
  │   │
  │   └─ spawn(POST {server_url}/tools/invoke)
  │       executor.py:67-77   ← fire-and-forget，不等待结果！
  │
  ├─ Redis: SET "round:{session}:{run_id}" = 工具总数
  │   runner.py:486
  │
  ├─ _finish_or_drain()
  │   └─ session 状态 → "waiting"
  │
  └─ ★ session-manager 的这个 task 结束了。进程空闲。
```
**完整的跨服务调用链**（以 `exec` 工具为例）：
```plain
① session-manager  ──POST /tools/invoke──→  core-tool-server (:38083)
   executor.py:77                              server.py:_invoke()

                                               ② 解析 session_key
                                                  初始化 SessionRequestContext

                                               ③ spawn_normal_task()
                                                  background.py:171
                                                  └─ 执行 tool 函数

                                               ④ exec tool:
                                                  tools/exec.py
                                                  └─ call_worker_exec(payload, worker_url)
                                                     worker_client.py:39-53

                   ┌──────────────────────────────────────────┐
                   │         worker (:28082)                  │
                   │  POST /process/exec                      │
                   │  └─ /bin/bash -c "{command}"             │
                   │     └─ 在隔离的沙盒容器中执行            │
                   │        └─ 返回 stdout/stderr/exit_code   │
                   └──────────────────────────────────────────┘

                                               ⑤ 工具完成
                                                  _normal_run_and_report()
                                                  background.py:35

                                               ⑥ POST /tool-result
                                                  → session-manager
                                                  chat.py:127

⑦ session-manager 收到 tool-result:
   chat.py:128-187
   ├─ 检查 Redis pending key 是否存在（防重复）
   ├─ MySQL: INSERT INTO messages (role="tool", content=result)
   ├─ Redis: DECR "round:{session}:{run_id}"  ← 原子减 1
   │
   └─ if remaining == 0:
      ├─ Redis: DELETE batch_meta, pending_batch
      ├─ MySQL: UPDATE sessions SET status="running"
      └─ launch_llm_round()  ← ★ 新一轮从这里开始！
```
**关键数据流**：
|数据|存储位置|作用|
|:----|:----|:----|
|工具注册（server_url）|MySQL tool_registry|路由到正确的工具服务器|
|会话的 worker_url|MySQL sessions|工具服务器路由到正确的 Worker|
|Pending 追踪|Redis pending:{session}:{call_id}|检测超时（120s TTL）|
|轮次计数|Redis round:{session}:{run_id}|追踪还有几个工具未完成|
|Batch 元数据|Redis batch_meta:{session}:{run_id}|call_id 到 tool_name 映射|
|工具结果|MySQL messages|持久化，下一轮 LLM 读取|

### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|工具与 Agent 在同一进程|工具在独立服务中，通过 HTTP 调用|
|工具崩溃影响 Agent|进程隔离，Worker 崩溃不影响 session-manager|
|无法为会话提供隔离沙盒|每个会话绑定独立 Worker 容器|
|工具执行能力无法扩容|tool-server 可独立水平扩展|
|工具执行阻塞 Agent 循环|fire-and-forget，session-manager 立即释放|
|工具必须用同一种语言|工具服务器只需实现 /tools/manifest + /tools/invoke|


---

## ⑤ 收集结果

### 通用职责

将工具执行结果追加到对话历史中，作为下一轮 LLM 调用的输入。

### OpenCode / OpenClaw 怎么做

**自动/手动追加到内存**：

```plain
OpenCode:  AI SDK 自动将 tool-result 加入上下文 → 写入 SQLite Part
OpenClaw:  state.messages.push({ role: "toolResult", content: result })
```
结果在**同一进程的内存**中。下一轮 LLM 调用直接从内存读取。
### LoopAgent 怎么做

```plain
POST /api/v1/sessions/{key}/tool-result
  │
  ├─ 检查 Redis pending key
  │   chat.py:133-135  ← 防止重复回调
  │
  ├─ MySQL: INSERT INTO messages
  │   chat.py:157-163  (role="tool", tool_call_id, content)
  │
  ├─ Redis: DECR "round:{session}:{run_id}"
  │   chat.py:172  ← 原子减 1
  │
  └─ if remaining == 0: 保证batch工具调用全部返回
      ├─ Redis: DELETE batch_meta, pending_batch
      └─ launch_llm_round(stop_if_no_pending=False)
          └─ 下一轮从 MySQL 加载历史（包含刚写入的 tool result）
```
源码：`chat.py:127-187`。
**轮次计数器的关键作用**：

```plain
一轮 LLM 调用产生 3 个工具调用：
  Redis: SET "round:{session}:{run_id}" = "3"

工具 A 完成 → DECR → "2" (≠ 0, 不触发)
工具 B 完成 → DECR → "1" (≠ 0, 不触发)
工具 C 完成 → DECR → "0" (== 0, 触发 launch_llm_round！)
```
这是**分布式聚合**：多个工具服务器的回调可能打到不同的 session-manager 实例，
 但 Redis 的原子 DECR 确保只有最后一个完成者触发下一轮。

### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|结果在内存中，进程崩溃丢失|MySQL 持久化 messages 表|
|无法跨进程传递结果|HTTP 回调 + MySQL 共享数据库|
|并发结果聚合困难|Redis 原子 DECR 计数器|
|多 pod 部署时结果路由|任意 pod 都可处理 tool-result，Redis 协调|


---

## ⑥ 压缩上下文

### 通用职责

当对话历史超过模型上下文窗口时，压缩旧消息。

### 三方对比

**OpenCode** — LLM 生成 Markdown 摘要：

```plain
isOverflow(tokens, model)
  └─ 调用 "compaction" agent（无工具）生成摘要
     └─ 保存为 role="compaction" 消息，带 cutoff_seq
```
**OpenClaw** — 渐进式压缩（最多 3+2 次）：
```plain
context_overflow error
  ├─ 第 1 次：只修剪工具输出
  |  如果失败，还是超长
  ├─ 第 2 次：LLM 生成摘要
  └─ 第 3 次：更激进的摘要
timeout + high token
  └─ 最多 2 次压缩
```
### LoopAgent 怎么做

```plain
_finish_or_drain()
  └─ if total_tokens > compaction_length:
      └─ enqueue_pending(source="compact")
          └─ 下一轮 launch_llm_round() 优先处理 compact pending

_do_compact(session_key)
  ├─ 序列化旧消息为 Markdown
  ├─ 调用 LLM 生成结构化摘要（Goal/Progress/Decisions/Next Steps）
  ├─ 保存为 role="compaction" 消息，带 cutoff_seq
  └─ 之后 load_history() 自动跳过 cutoff_seq 之前的消息
```
源码：`runner.py:575-584`（触发）、`compaction.py`（执行）。
**LoopAgent 的特殊之处**：压缩请求通过 **pending_messages 表** 排队（`source="compact"`），与其他消息（send、notify）走同一个 drain 通道。在 `launch_llm_round()` 中，compact pending 被优先处理。

### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|压缩在内存中完成|压缩结果写入 MySQL，跨 pod 可见|
|压缩请求可能丢失|通过 pending_messages 持久化排队|
|无法与其他消息协调|统一的 drain 机制保证顺序|


---

## ⑦ 循环终止

### 通用职责

判断 LLM 是否要继续调用工具，如果不需要则输出最终消息并结束。

### 三方对比

**OpenCode** — `while(true)` 中检查 finishReason：

```plain
finishReason !== "tool-calls"  → break
step >= maxSteps              → 注入 MAX_STEPS 消息，强制停止
```
**OpenClaw** — 双层 while + 熔断器：
```plain
stopReason !== "toolUse"  → 内层 break
idleConsecutiveCount > MAX → 熔断器触发
```
### LoopAgent 怎么做

**状态机驱动，没有 while 循环**：

```plain
                    ┌───────┐
                    │ idle  │ ← 初始状态 / 最终状态
                    └───┬───┘
                        │ send / notify
                        ▼
                    ┌───┴────┐
              ┌────►│running │ ← LLM 正在生成
              │     └───┬────┘
              │         │ tool_calls dispatched
              │         ▼
              │     ┌────────┐
              │     │waiting │ ← 等待工具回调
              │     └───┬────┘
              │         │ POST /tool-result (remaining == 0)
              │         ▼
              │     ┌────────┐
              └─────│running │ ← launch_llm_round() 自动重启
         if no      └───┬────┘
         tool_calls      │ no tool_calls
                          ▼
                      ┌───────┐
                      │ idle  │
                      └───────┘
```
`_finish_or_drain()` 中的逻辑（`runner.py:537-590`）：
```python
if handle.tool_calls:
    # 有工具调用 → 等待
    update_session_status(session_key, "waiting")   # MySQL 更新
    return

# 没有工具调用 → 空闲
update_session_status(session_key, "idle")          # MySQL 更新

# 检查是否需要重新启动
if handle.had_group_expansions:
    launch_llm_round(stop_if_no_pending=False)      # 工具组展开，立即重跑
    return

if handle.had_unavailable_tools:
    launch_llm_round(stop_if_no_pending=False)      # 工具不可用，重跑
    return

# 正常结束：尝试 drain 更多 pending 消息
launch_llm_round()  # stop_if_no_pending=True
```
**超时恢复**（后台守护，`tool_timeout.py:70-88`）：
```plain
每 30 秒轮询 MySQL：
  SELECT * FROM sessions
  WHERE status = "waiting"
    AND updated_at < (now - 120s)
    AND is_deleted = false

找到卡住的 session →
  ├─ 获取 Redis 锁
  ├─ 写入超时消息到 MySQL
  ├─ 释放锁
  └─ launch_llm_round()  ← 恢复会话
```
### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|循环状态在内存中|MySQL status 字段：idle/running/waiting|
|进程崩溃 → session 卡死|后台 30s 轮询检测 + 自动恢复|
|无法跨 pod 恢复|状态在 DB，任何 pod 都可接手|
|工具超时无法检测|Redis TTL 120s + DB 轮询双重保障|


---

## ⑨ 特殊优化 A：Background Task + Notify 机制

### 单进程方案的问题

OpenCode 和 OpenClaw 中，工具执行是**同步等待**的（即使底层是 async）：

* LLM 调用 `exec("npm run build")` → Agent 循环**阻塞直到命令完成**

* 如果命令运行 10 分钟，这 10 分钟内 Agent 无法做任何其他事

* 用户也看不到中间状态

### LoopAgent 的解决方案：两级异步

LoopAgent 区分两种工具执行模式：

|模式|完成路径|适用场景|
|:----|:----|:----|
|**Normal task**|完成 → POST /tool-result → decr 计数器 → 所有完成后重启 LLM|快速工具（read, exec, grep）|
|**Background task**|完成 → 先POST /tool-result → LLM继续运行，执行其他任务 → 后台任务完成，POST /notify → 入队 pending → 新 LLM 轮次|长时间运行的任务（process.start）|

**Normal task 生命周期**（大多数工具）：

```plain
LLM 调用 exec("ls -la")
  → dispatch_tool() → POST /tools/invoke → core-tool-server
    → call_worker_exec() → Worker 执行 → 返回结果
    → POST /tool-result → session-manager
      → decr counter → remaining==0 → launch_llm_round()
```
**Background task 生命周期**（`process.start` 示例）：
```plain
LLM 调用 process.start("npm run build")
  → dispatch_tool() → POST /tools/invoke → core-tool-server
    → call_worker_start() → Worker 启动后台进程 → 得到 pid
    → spawn_background_task(_poll, timeout=420s)
    │   │
    │   ├─ MySQL: INSERT BackgroundTaskRow (status="running")
    │   ├─ 立即返回给 normal_task: "后台进程已启动, pid=xxx"
    │   │
    │   └─ _poll() 在后台持续运行（每 3 秒检查一次）
    │       └─ 进程完成 → _bg_run_and_notify()
    │           ├─ MySQL: UPDATE BackgroundTaskRow SET status="completed"
    │           └─ notify_session()
    │               → POST /api/v1/sessions/{key}/notify
    │
    ├─ normal_task 完成 → POST /tool-result
    │   → session-manager 收到 "后台进程已启动"
    │   → decr counter → remaining==0 → launch_llm_round()
    │       → LLM 看到 "后台进程已启动" → 可以继续做其他事
    │
    ... 时间流逝（Worker 在后台跑 build）...
    │
    └─ notify 到达 session-manager:
        → enqueue_pending(source="notify", content="build 完成, stdout=...")
        → launch_llm_round()
            → LLM 看到 build 结果 → 可以基于结果继续工作
```
源码：
* `een/een/sdk/agents/background.py` — `spawn_normal_task()`、`spawn_background_task()`

* `loop-agent-core-tool-server/app/services/tools/process/start.py` — `process.start` 实现

* `loop-agent-session-manager/app/api/chat.py:111-124` — notify 端点

**关键优势**：

* Agent 不需要等待长时间任务，可以继续对话

* 任务进度通过 `BackgroundTaskRow` 在 DB 中追踪，UI 可查询

* notify 消息与用户消息走同一个 pending 队列，保证顺序

* 超时保护：background task 有 420s 超时，超时后自动通知


---

## ⑨ 特殊优化 B：Tool Group 展开 / 折叠机制

### 单进程方案的问题

OpenCode 有 15+ 个工具，OpenClaw 有 20+ 个工具，全部平铺在 LLM 的工具列表中。工具越多：

* LLM 越容易选错工具

* Token 开销越大（每个工具的 description + parameters 都要发给 LLM）

* LLM 的注意力被分散

### LoopAgent 的解决方案：两级可见性状态机

工具按**点分层级**组织：

```plain
memory                    ← group (type="group"), 折叠时可见
memory.write              ← child tool, 折叠时隐藏
memory.read               ← child tool, 折叠时隐藏
memory.search             ← child tool, 折叠时隐藏
memory.delete             ← child tool, 折叠时隐藏
process                   ← group
process.start             ← child tool
process.list              ← child tool
process.output            ← child tool
process.kill              ← child tool
```
**状态存储在 MySQL**（`session_tool_expansions` 表）：
|group_key|expanded|expand_rounds_remaining|
|:----|:----|:----|
|memory|False|0|
|process|False|0|

**完整生命周期**：

```plain
① 用户发送消息
   → tick_expansions()  ← 每个已展开 group 的 remaining 减 1
                           remaining 到 0 → 自动折叠
   → launch_llm_round()
       → init_expansions()  ← 确保 DB 中有所有 group 的行
       → expander.filter(expansions)  ← 计算可见工具集
       → LLM 只看到折叠后的工具列表

② LLM 调用 "memory" (group tool)
   → expander.expand(db, session_key, "memory")
       → MySQL: UPDATE session_tool_expansions
           SET expanded=True, expand_rounds_remaining=5
   → 返回给 LLM: "展开成功, 你将在下次调用时看到展开的工具"
   → handle.had_group_expansions = True

③ _finish_or_drain() 检测到 had_group_expansions
   → 自动 launch_llm_round(stop_if_no_pending=False)
   → 新一轮中 filter() 返回 memory.write, memory.read, memory.search, memory.delete
   → LLM 现在可以看到具体的 memory 子工具

④ 用户继续发送 4 条消息
   → 每次 tick: remaining 5 → 4 → 3 → 2 → 1 → 0
   → remaining == 0: expanded 自动设为 False
   → group 折叠，LLM 又只能看到 "memory" 占位符
```
**使用子工具时自动刷新**：如果 LLM 直接调用 `memory.write`（子工具已在展开状态），`_group_key("memory.write")` 提取 `"memory"`，调用 `expander.expand()` 重置 remaining 为 5。
源码：`een/een/sdk/agents/expansion.py`（完整 205 行）、`runner.py:305-316`（初始化）、`runner.py:448-466`（展开处理）、`runner.py:525-534`（tick 衰减）。

**关键优势**：

* 减少发给 LLM 的工具数量 → 降低 token 开销 → 提高选择准确率

* 状态在 MySQL 中 → 跨 pod 一致

* 自动折叠 → 避免工具列表无限膨胀

* 使用刷新 → 常用工具组保持展开


---

## ⑨ 特殊优化 C：环境变量完全隔离

### 单进程方案的问题

OpenCode 和 OpenClaw 中，工具执行的配置（API Key、路径等）是：

* 环境变量从**操作系统环境**继承，全局共享

* 或者在代码中硬编码

* 不同用户/会话之间**无法隔离**

### LoopAgent 的解决方案：三级隔离模型

```plain
Account 级别                     Session 级别                     Tool 执行时
============                     =============                     ===========
account_env_vars                 session_env_vars                  session_key()
(account_id, name, value)        (session_key, name, value)         │
  │                                │                               │
  │   创建 session 时 cascade      │                               │
  ├──────────────────────────────►│                               │
  │   account_env + body.env_vars │                               │
  │   = 合并后的 session_env_vars │                               │
  │   (session 值覆盖 account 值) │                               │
  │                                │                               │
  │                                │◄──────────────────────────────┘
  │                                │        resolve_env(session_key)
  │                                │        MySQL: SELECT * FROM session_env_vars
  │                                │        WHERE session_key = ?
  │                                │        → { "EXA_API_KEY": "xxx", "4S_TOKEN": "yyy" }
```
**三级存储**：
|级别|表|作用|示例|
|:----|:----|:----|:----|
|Account|account_env_vars|账户级共享配置|4S_AUTHORIZATION token|
|Session|session_env_vars|会话级独立配置|EXA_API_KEY、自定义变量|
|Tool 执行时|从 session_key() 解析|工具函数通过 DB 查询获取|resolve_env(session_key)|

**Cascade 机制**（创建 session 时）：

```python
# account-manager/app/api/account.py:206-217
env_vars = {}
aer = await resolve_account_env(account_id)    # ① 读 account 级别
if aer.is_ok:
    env_vars = dict(aer.ok)
if body.env_vars:
    env_vars.update(dict(body.env_vars))         # ② session 级别覆盖

for name, value in env_vars.items():
    db.add(SessionEnvVarRow(                     # ③ 写入 session 级别
        session_key=key, name=name, value=value
    ))
```
**运行时 cascade**（修改 account 配置时）：
```plain
PATCH /api/v1/accounts/{id}/config?cascade=true
  → _cascade() 遍历该 account 下所有 session
  → 对每个 session upsert SessionEnvVarRow
```
**工具读取环境变量的模式**：
```python
# Session 级别（大多数工具）
@tool(name="exa-search", ...)
async def exa_search(params):
    sk = session_key()                    # 从请求上下文获取
    env_vars = await resolve_env(sk)      # 查 session_env_vars 表
    api_key = env_vars.get("EXA_API_KEY")

# Account 级别（需要跨 session 共享的工具）
async def get_token():
    account_id = await require_account_id()        # session → account 映射
    token = await read_account_env(account_id, "4S_AUTHORIZATION")
```
**工具声明环境变量依赖**：
```python
@tool(name="exa-search",
      description="Exa AI 语义搜索",
      required_env=["EXA_API_KEY"])     # ← 声明必需的环境变量
async def exa_search(params): ...
```
UI 会根据 `required_env` / `optional_env` 显示配置提示。
**Fork 时完全复制**：创建 session 副本时，所有 `SessionEnvVarRow` 原样复制到新 session，保持完全独立。

### LoopAgent 解决了什么问题

|单进程问题|LoopAgent 方案|
|:----|:----|
|环境变量全局共享，无法隔离|session 级别 MySQL 存储，完全隔离|
|多租户无法共享配置|account 级别 + cascade 机制|
|配置变更需要重启|DB 实时读取，每次工具调用重新查询|
|密钥硬编码或依赖 OS 环境变量|结构化存储 + 权限控制|


---

## 总结：跨服务架构的本质

```plain
单进程 Agent Loop:
  while(true) {
    LLM_call() → execute_tools_in_process() → continue_or_break
  }
  所有状态在内存中。循环在函数调用栈中。

LoopAgent Agent Loop:
  launch_llm_round()
    → LLM_call() → spawn(dispatch_to_tool_server)
    → session status = "waiting"
    → 进程空闲

  ... HTTP 回调链 ...

  POST /tool-result (remaining == 0)
    → save_result_to_mysql()
    → launch_llm_round()    ← 循环的"回去"发生在这里
    → session status = "running"

  所有状态在 MySQL/Redis 中。循环的"转身"发生在网络边界。
```
|维度|OpenCode|OpenClaw|LoopAgent-neo|
|:----|:----|:----|:----|
|状态存储|SQLite + 内存|JSONL + 内存|MySQL + Redis|
|工具执行|进程内函数|进程内函数|跨服务 HTTP|
|会话隔离|无|无|每会话独立 Worker|
|水平扩展|不支持|有限|每个服务独立扩缩|
|故障恢复|丢失状态|丢失状态|DB 持久化 + 超时恢复|
|多租户|单用户|有限|完整多租户|
|工具动态注册|MCP|插件|HTTP POST + DB|
|长任务支持|阻塞|阻塞|Background Task + Notify|
|工具数量控制|无|无|Tool Group 展开/折叠|
|配置隔离|OS 环境变量|OS 环境变量|三级 DB 隔离|


# LoopAgent 架构设计：三层解耦

> LoopAgent 实现了**控制面 — Agent 环境 — 执行环境**的完全解耦。
>    这意味着：前端可以是任何控制面（企微侧边栏、Web、手机 App），
>    Session 运行和 Tool 执行完全在云端，
>    需要 filesystem / 命令执行的工具则通过 Worker 在任意机器上执行。 

---

## 核心架构：三层解耦

```plain
┌─────────────────────────────────────────────────────────────────────┐
│                         第一层：控制面                                │
│                  Control Plane（任意前端）                            │
│                                                                     │
│   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐          │
│   │ 企微侧边栏 │  │ Web App  │  │ 手机 App  │  │ CLI 工具  │          │
│   └─────┬────┘  └─────┬────┘  └─────┬────┘  └─────┬────┘          │
│         │             │             │             │                 │
│         └─────────────┴──────┬──────┴─────────────┘                 │
│                                │                                     │
│                    POST /api/v1/sessions/{key}/notify                │
│                    或 POST /api/v1/sessions/{key}/send               │
└────────────────────────────────┼────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       第二层：Agent 环境                              │
│                    Agent Environment（纯云端）                        │
│                                                                     │
│   ┌──────────────────┐  ┌──────────────────┐  ┌────────────────┐   │
│   │ account-manager  │  │ session-manager   │  │ MySQL + Redis  │   │
│   │ 账号/会话/配置    │  │ 消息调度/LLM 循环  │  │ 状态持久化     │   │
│   └────────┬─────────┘  └────────┬─────────┘  └────────────────┘   │
│            │                      │                                   │
│            │   ┌──────────────────┴──────────────────┐              │
│            │   │          Tool Servers（云端）         │              │
│            │   │                                      │              │
│            │   │  ┌──────────────┐  ┌──────────────┐ │              │
│            │   │  │ core-tool    │  │ misc-tool    │ │              │
│            │   │  │ memory/      │  │ media.image  │ │              │
│            │   │  │ history/     │  │ media.video  │ │              │
│            │   │  │ read/write/  │  │              │ │              │
│            │   │  │ grep/glob/   │  └──────────────┘ │              │
│            │   │  │ exec/...     │  ┌──────────────┐ │              │
│            │   │  └──────┬───────┘  │ datacenter   │ │              │
│            │   │         │          │ wxcli.* 查询  │ │              │
│            │   │         │          └──────────────┘ │              │
│            │   │         │          ┌──────────────┐ │              │
│            │   │         │          │ integration-backend│ │              │
│            │   │         │          │ result-report│ │              │
│            │   │         │          └──────────────┘ │              │
│            │   └─────────┼───────────────────────────┘              │
│            │             │                                          │
│            │   需要 fs/exec 的工具？                                 │
│            │             │                                          │
└────────────┼─────────────┼──────────────────────────────────────────┘
             │             │
             │             ▼
┌────────────┼─────────────────────────────────────────────────────────┐
│            │          第三层：执行环境                                 │
│            │          Execution Environment（任意位置）               │
│            │                                                         │
│            │   ┌─────────────────────────────────────────────────┐  │
│            │   │                Worker                           │  │
│            │   │                                                 │  │
│            │   │  /process/exec   — 同步执行命令                   │  │
│            │   │  /process/start  — 启动后台进程                   │  │
│            │   │  /process/kill   — 终止进程                      │  │
│            │   │  /process/stdin  — 向进程发送输入                  │  │
│            │   │  /process/output — 获取进程输出                   │  │
│            │   │                                                 │  │
│            │   │  /fs/read        — 读取文件                      │  │
│            │   │  /fs/write       — 写入文件                      │  │
│            │   │  /fs/list        — 列出目录                      │  │
│            │   │  /fs/stat        — 文件信息                      │  │
│            │   │  /fs/delete      — 删除文件                      │  │
│            │   │                                                 │  │
│            │   │  /workspace      — 工作区信息 + capabilities      │  │
│            │   └─────────────────────────────────────────────────┘  │
│            │                                                         │
│            │   Worker 可以部署在：                                     │
│            │   ├── ☁️ k8s 容器（通过 account-manager 的               │
│            │   │   POST /api/v1/worker/container 自动创建）           │
│            │   ├── 💻 本地电脑（在本机启动 worker 服务，操控本机）     │
│            │   └── 🖥️ 远程服务器（POST /api/v1/worker/register 注册）  │
│            │                                                         │
└────────────┴─────────────────────────────────────────────────────────┘

---
```


## 第一章：工具的两类划分

### 1.1 第一类：纯云端工具（不需要 Worker）

这类工具只需要网络 API 调用，完全在云端执行：

|工具|说明|执行环境|
|:----|:----|:----|
|media.image|调用 AI Service 生成图片|Tool Server → AI Service API|
|media.video|调用 AI Service 生成视频|Tool Server → AI Service API|
|result-report|上报生成结果|Tool Server → 内存|
|wxcli.*|查询学生数据/课程信息/4S 数据|Tool Server → wxcli HTTP API|
|deep-communication-helper|获取沟通工作流指南|Tool Server → 内部逻辑|
|login / login.check|登录态管理|Tool Server → 外部 API|
|web search|搜索引擎|Tool Server → Search API|

**关键洞察**：如果只需要这类工具，LoopAgent 可以变成一个**纯云端服务**——无需任何本地部署，无需 Worker，开箱即用。

这正是企微辅导场景（`loop-agent-integration-backend`）的情况：老师通过企微发消息 → 纯云端的 Tool Server 执行图片生成、视频生成、数据查询 → 结果返回。整个过程没有任何本地依赖。

### 1.2 第二类：需要执行环境的工具（依赖 Worker）

这类工具需要访问文件系统或执行命令，通过 Tool Server 调用 Worker API 实现：

|工具|Worker API|说明|
|:----|:----|:----|
|read|POST /fs/read|读取文件内容|
|write|POST /fs/write|写入文件|
|patch|POST /fs/write|编辑文件|
|glob|POST /process/exec|文件搜索|
|grep|POST /process/exec|内容搜索|
|ls|GET /fs/list|目录列表|
|exec|POST /process/exec|执行命令|
|process.start|POST /process/start|启动后台进程|
|process.kill|POST /process/{pid}/kill|终止进程|
|process.stdin|POST /process/{pid}/stdin|发送输入|
|process.output|GET /process/{pid}/output|获取输出|

**Tool Server 到 Worker 的调用方式**（`core-tool-server/app/services/worker_client.py`）：

```python
@async_safe
async def call_worker_exec(payload: WorkerExecPayload, worker_url: str) -> WorkerExecResult:
    http = state.http_client()
    result = await http.post(
        f"{worker_url}/process/exec",
        json=payload.model_dump(exclude_none=True),
        timeout=float(payload.timeout + 10),
    )
    return _parse(result.ok.text, WorkerExecResult)

@async_safe
async def call_worker_fs_read(path: str, worker_url: str, ...) -> FsReadResult:
    http = state.http_client()
    result = await http.post(
        f"{worker_url}/fs/read",
        json={"path": path, "offset": offset, "limit": limit},
        timeout=30.0,
    )
    return _parse(result.ok.text, FsReadResult)
```
**每个需要 Worker 的工具都通过**`session_key`**解析对应的**`worker_url`（`core-tool-server/app/services/tools/exec.py`）：
```python
s = await resolve_session(session_key())
if s is None or not s.worker_url:
    raise ValueError("session has no worker_url")
wurl = s.worker_url
# 然后用 wurl 调用 Worker API
```
### 1.3 两类工具的运行路径对比

```plain
纯云端工具的调用路径（无需 Worker）：
┌──────────┐    ┌───────────┐    ┌──────────┐
│ Session  │───▶│ Tool      │───▶│ 外部 API  │
│ Manager  │    │ Server    │    │          │
└──────────┘    └───────────┘    └──────────┘
    云端            云端           第三方服务

需要 Worker 的工具调用路径：
┌──────────┐    ┌───────────┐    ┌──────────┐    ┌──────────┐
│ Session  │───▶│ Tool      │───▶│ Worker   │───▶│ 本地 FS   │
│ Manager  │    │ Server    │    │          │    │ / 进程    │
└──────────┘    └───────────┘    └──────────┘    └──────────┘
    云端            云端           执行环境        执行环境

---
```


## 第二章：Worker — 执行环境的任意部署

### 2.1 Worker 的本质

Worker 是一个轻量级的 HTTP 服务，暴露文件系统和进程管理的 REST API。它不关心 Agent 逻辑，不关心 LLM，只负责"在它所在的机器上执行操作"。

**Worker 的 API 清单**（`loop-agent-worker/app/api/worker.py`）：

```plain
进程管理:
  POST /process/exec         — 同步执行命令（等待完成，返回 stdout/stderr/exit_code）
  POST /process/start        — 异步启动后台进程（返回 pid）
  GET  /process/list         — 列出所有进程
  GET  /process/{pid}        — 查看进程状态
  GET  /process/{pid}/output — 获取进程输出（支持 tail + filter）
  POST /process/{pid}/kill   — 终止进程
  POST /process/{pid}/stdin  — 向进程发送 stdin

文件系统:
  GET  /fs/stat              — 文件/目录信息
  POST /fs/read              — 读取文件内容（支持 offset + limit）
  POST /fs/write             — 写入文件
  GET  /fs/list              — 列出目录内容
  POST /fs/delete            — 删除文件/目录

其他:
  GET  /workspace            — 工作区信息（路径 + capabilities）
  GET  /health               — 健康检查
  PUT  /api/env              — 设置环境变量（注入到子进程）
```
### 2.2 三种 Worker 部署方式

#### 方式一：k8s 容器（自动创建）

通过 account-manager 的 API 自动创建 Worker 容器：

```bash
POST /api/v1/worker/container
{ "name": "user-alice" }
```
account-manager 调用 `box_client.create_worker_box()` ，在box.tal.com平台，创建 k8s Pod，自动注册 Worker URL。
**适用场景**：需要隔离的执行环境，每个用户/会话一个容器。

#### 方式二：本地电脑

在本机启动 Worker 服务：

```bash
# 在你的 MacBook / Linux 电脑上
cd loop-agent-worker
uvicorn app.main:app --port 8080
```
然后注册到 account-manager：
```bash
POST /api/v1/worker/register
{ "name": "my-laptop", "worker_url": "http://my-laptop-ip:8080" }
```
**适用场景**：Vibe Coding！Agent 操控你的本地电脑——读写文件、执行命令、启动进程。
#### 方式三：远程服务器

在任意有网络的服务器上启动 Worker，注册到 account-manager。

**适用场景**：团队共享的构建服务器、测试环境、GPU 服务器等。

### 2.3 Session → Worker 的绑定

Worker URL 是 Session 级别的配置。创建 Session 时指定 Worker：

```plain
Account 创建时可以设置默认 worker_url
    │
    ▼
Session 创建时继承 Account 的 worker_url
    │ 也可以在 PATCH /sessions/{key}/config 中覆盖
    ▼
Tool Server 调用 Worker API 时，通过 session_key 解析 worker_url
```
这意味着：
* 同一个 Agent 可以在不同时间操作不同的 Worker

* 不同的 Session 可以绑定到不同的 Worker

* Worker 的切换只需要修改 Session 配置，无需重启任何服务


---

## 第三章：与 Agent Client Protocol（ACP）的对比

### 3.1 什么是 ACP

Agent Client Protocol（ACP）是 Zed、OpenClaw 采用的协议，定义了 Agent 与客户端之间的标准化通信方式。

ACP 的核心操作（`@agentclientprotocol/sdk`）：

```typescript
zInitializeRequest   // 初始化连接
zNewSessionRequest   // 创建新会话
zLoadSessionRequest  // 加载已有会话
zPromptRequest       // 发送 prompt
zResumeSessionRequest // 恢复会话
zCloseSessionRequest // 关闭会话
zListSessionsRequest // 列出会话
zSessionNotification // 会话通知（Agent → Client）
```
ACP 的 Client Capabilities 声明：
```typescript
clientCapabilities: {
  fs: { readTextFile: false, writeTextFile: false },  // 客户端是否提供文件系统
  terminal: false,                                      // 客户端是否提供终端
}
```
### 3.2 ACP 实现了几层解耦？

```plain
ACP 的架构：

┌──────────────────┐          ┌──────────────────┐
│    Client        │◄────────▶│    Agent         │
│  （控制面）       │   ACP    │  （Agent 环境 +   │
│                  │  协议    │   执行环境合一）    │
└──────────────────┘          └──────────────────┘

解耦层数：1 层（控制面 vs Agent）
```
ACP 做到了**控制面和 Agent 的解耦**——任何实现了 ACP 的客户端都可以连接任何实现了 ACP 的 Agent。但 Agent 环境和执行环境是**合一的**——文件读写、命令执行都在 Agent 进程内部完成。
### 3.3 LoopAgent 实现了几层解耦？

```plain
LoopAgent 的架构：

┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   控制面      │     │  Agent 环境   │     │   执行环境    │
│              │     │              │     │              │
│ 企微 / Web /  │────▶│ AM + SM +    │────▶│   Worker     │
│ 手机 / CLI   │     │ Tool Servers │     │              │
│              │     │              │     │ 容器/本机/    │
│  任意前端     │     │   纯云端      │     │ 远程服务器    │
└──────────────┘     └──────────────┘     └──────────────┘

解耦层数：3 层（控制面 ← Agent 环境 ← 执行环境）
```
LoopAgent 做到了**三层完全解耦**：
|层|解耦内容|LoopAgent 实现|ACP 实现|
|:----|:----|:----|:----|
|第一层|控制面 ↔ Agent|✅ 任何前端通过 HTTP API 接入|✅ 任何客户端通过 ACP 接入|
|第二层|Agent ↔ 执行环境|✅ Tool Server 通过 HTTP 调用 Worker|❌ 执行环境在 Agent 内部|
|第三层|执行环境的位置|✅ Worker 可部署在任意机器|❌ 只能在 Agent 所在机器|

### 3.4 三层解耦意味着什么

**场景一：手机 Vibe Coding**

```plain
用户在手机上打开 App
    │
    │ 控制面（手机 App）
    │ 通过 HTTP API 发送消息
    ▼
LoopAgent 云端 Agent 环境
    │ LLM 推理在云端运行
    │ 工具调用在云端 Tool Server 执行
    │
    │ 需要 read/write/exec 时
    │ 通过 HTTP 调用用户电脑上的 Worker
    ▼
用户电脑上的 Worker 服务
    │ 读写用户电脑上的文件
    │ 在用户电脑上执行命令
    ▼
用户电脑上的代码项目
```
**用户的体验**：
* 在手机上说"帮我重构这个函数"

* Agent 在云端思考，调用工具

* 工具通过用户电脑上的 Worker 读写代码、执行测试

* 结果实时推送到手机 App

**技术上发生了什么**：

1. 手机 App → `POST /api/v1/integration_notify`（或 `/sessions/{key}/send`）

2. session-manager 启动 LLM 循环（云端）

3. LLM 决定调用 `read` 工具 → core-tool-server → `POST http://user-pc:38090/fs/read`

4. LLM 决定调用 `patch` 工具 → core-tool-server → `POST http://user-pc:38090/fs/write`

5. LLM 决定调用 `exec` 工具 → core-tool-server → `POST http://user-pc:38090/process/exec`

6. 工具结果回传 session-manager → LLM 继续推理 → 最终结果推送到手机

**关键**：Agent 的"大脑"（LLM）和"手"（Worker）可以分布在不同机器上。手机只是控制面，真正的计算和执行分布在云端和用户电脑上。

**场景二：纯云端 SaaS（企微辅导）**

不需要 Worker，所有工具都是云端 API 调用。用户通过企微发消息 → 云端完成一切。

**场景三：团队共享构建服务器**

多个开发者的 Session 绑定到同一个 Worker（构建服务器），Agent 可以在共享环境中执行构建、测试、部署。


---

## 第四章：总结

### 4.1 三层解耦的价值

|维度|传统 Agent（OpenCode/OpenClaw）|ACP|LoopAgent|
|:----|:----|:----|:----|
|控制面|固定（CLI / TUI）|✅ 解耦|✅ 解耦|
|Agent 环境|单进程|Agent + 执行合一|✅ 纯云端微服务|
|执行环境|Agent 所在机器|Agent 所在机器|✅ Worker 任意位置|
|水平扩展|不支持|不支持|✅ 每层独立扩展|
|手机可用|❌|部分（取决于 Agent）|✅ 原生支持|
|云原生|❌|❌|✅|
|本地开发|✅|✅|✅（Worker 部署在本地）|

### 4.2 一句话总结

> **LoopAgent = 控制面解耦（像 ACP）+ Agent 云端化 + Worker 分布式执行。**
>    三层各自独立部署、独立扩展、独立演进。
>    这使得"手机上操控 Agent，Agent 在云端思考，在用户电脑上编码"成为现实。 

# 功能扩展：Skill vs MCP vs Tool Server

当前LoopAgent与开源项目的主要差距就在于它们长期迭代的功能。

例如OpenClaw有：

* channel功能，能接入飞书、知音楼等

* 记忆 + dreaming功能，自动提取重要内容

* ...

Agent的上限与如何能够支持功能扩展密切相关。接下来，我们会对比三种主流的扩展方法。


## 核心结论

||Skill|MCP|Tool Server|
|:----|:----|:----|:----|
|**本质**|自然语言描述 + 脚本片段|有状态双向 RPC 协议|无状态 HTTP 工具调用|
|**对非研发人员**|最友好（写 Markdown 即可）|不友好（需写 MCP Server）|不友好（需写 HTTP 服务）|
|**对研发人员**|实现快（Markdown），维护、观测困难|实现复杂|需要实现服务，可维护、观测性好|
|**Token 消耗**|高（每次注入完整 SKILL.md）|低（只传工具 schema）|低（只传工具 schema）|
|**可靠性**|低（依赖环境 + 后续处理）|中（依赖长连接状态）|高（HTTP + 类型校验）|
|**并行调用**|不支持|支持|支持|
|**输出可控性**|低（LLM 自行解析）|中（返回原始文本）|高（结构化输出）|
|**云部署兼容**|需要执行环境|不兼容（stdio 为主）|原生兼容|
|**LoopAgent 策略**|兼容（作为 Tool 实现）|不兼容|原生支持|


---

## 一、Skill

### 1.1 什么是 Skill

Skill 的本质是一段 **Markdown 文档**，告诉 Agent "遇到某类任务时应该怎么做"。它不是一个可执行程序，而是一份**自然语言操作指南**。

OpenCode 的 Skill 定义（`packages/opencode/src/skill/index.ts:38-43`）：

```typescript
export const Info = Schema.Struct({
  name: Schema.String,           // 技能名称
  description: Schema.optional(Schema.String),  // 描述
  location: Schema.String,       // SKILL.md 文件路径
  content: Schema.String,        // SKILL.md 完整内容
})
```
OpenClaw 有 58 个 bundled skills，OpenCode 通过 `SKILL.md` 文件发现并加载技能。Skill 的文件格式：
```markdown
---
name: my-skill
description: 做某件事的技能
---

# 具体操作步骤

1. 第一步：调用 xxx 工具
2. 第二步：根据结果调用 yyy 工具
3. 第三步：用 jq 处理输出，提取 xxx 字段
```
### 1.2 Skill 的优势：对非研发人员最友好

写一个 Skill 只需要写 Markdown。不需要编程，不需要部署服务，不需要理解任何协议。一个不懂代码的老师、产品经理，只要能用自然语言描述清楚操作步骤，就能创建一个 Skill。

### 1.3 Skill 的三个核心问题

#### 问题一：Token 消耗高

Skill 的内容（整个 SKILL.md）在使用时会注入到每次 LLM 调用中。当一个 Skill 引用其他 Skill 时，token 消耗进一步叠加。

```plain
单次 LLM 调用的 system prompt = 基础 prompt + Skill A 全文 + Skill B 全文 + ...
```
如果一个 Skill 有 2000 字，引用了 3 个其他 Skill，每次调用额外消耗 8000+ token。在 LoopAgent 的多租户场景下，这意味着每个会话、每一轮 LLM 调用都要重复支付这些 token 成本。
#### 问题二：质量参差不齐，运行成功与否依赖环境

Skill 中的操作步骤往往包含 bash 命令、jq 管道、curl 调用等。这些步骤能否成功执行，完全取决于运行时环境：

* 目标工具是否安装？（jq、curl、python…）

* API Key 是否配置？

* 网络是否可达？

* 操作系统是否兼容？

一个 Skill 在 A 的机器上完美运行，到 B 的机器上可能全部失败。

#### 问题三：需要后续处理，出错概率大幅提升

Skill 通常通过直接调用接口（bash/curl）获取原始数据，然后需要 Agent 自行进行后续处理（加 jq 过滤、加 pipe 管道、解析 JSON…）。这个"LLM 自行处理"的环节是不可控的：

```plain
Agent 调用 curl 获取数据 → Agent 用 jq 过滤 → Agent 解析结果 → Agent 调用下一步
         ↑ 可能失败           ↑ LLM 可能写错 jq         ↑ LLM 可能误读
```
每多一步"LLM 自行处理"，就多一个不可控的失败点。对比原生 Tool：
```plain
Agent 调用 Tool → Tool 内部完成所有处理 → 返回结构化结果给 Agent
         ↑ 一次调用                              ↑ 确定性的输出
```
### 1.4 Skill vs Tool：并行调用和输出可控性

**并行调用**：Tool 原生支持并行。LLM 可以在一次 response 中同时调用多个 `tool_calls`，session-manager 并行 dispatch 到不同的 Tool Server。而 Skill 只是文本指南，Agent 必须串行执行其中的 bash 命令，无法并行。

**输出可控性**：Tool 可以直接将数据处理成适合 LLM 消费的格式（结构化 JSON、精简摘要、过滤后的关键信息），避免 Agent 自发进行不可控的解析逻辑。

**实际案例对比**：OpenClaw 的 Skill 方式 vs LoopAgent 的 `deep-communication-helper` Tool。

OpenClaw 的做法可能是通过 Skill 指导 Agent 调用一系列 API，然后 Agent 自行用 jq/pipe 处理。LoopAgent 的 `deep-communication-helper` 是一个原生 Tool，内部完成所有数据采集和处理，直接返回结构化的沟通建议。LoopAgent 的速度非常快——因为不需要 Agent 多轮试错来拼凑正确的 bash 命令和 jq 表达式。

### 1.5 LoopAgent 对 Skill 的做法

考虑到 Skill 对非研发人员（如使用企微辅导系统的老师）的友好性，LoopAgent 选择了**兼容但不原生**的策略：

> **Skill 不作为原生能力，而是像 OpenCode 和 OpenClaw 一样，把**`/skill`**作为一个 Tool。**
>    用专门的 **skill-manager 服务** 实现了 Skill 兼容能力。 
这意味着：

* Skill 以 Tool 的形式暴露给 Agent

* SkillManager实现skill相关能力，执行整个安装逻辑：为一个agent安装skill时，先将skill安装到worker的文件夹中，然后通过修改System Prompt block的形式让所有session感知

* Agent 调用 `skill` 工具时，skill-manager 服务读取 SKILL.md 内容并执行

* 整个Skill 功能作为外挂，不侵入LoopAgent核心逻辑


---

## 二、MCP Server

### 2.1 什么是 MCP

MCP（Model Context Protocol）是 Anthropic 提出的一个标准化协议，让 AI 应用能够连接外部工具和数据源。它定义了：

* **传输层**：stdio（标准输入输出管道）、SSE（Server-Sent Events）、WebSocket

* **协议层**：JSON-RPC 2.0 双向通信

* **能力层**：Tools、Resources、Prompts

OpenCode 的 MCP 客户端实现（`packages/opencode/src/mcp/index.ts`）支持三种传输：

```typescript
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js"
import { SSEClientTransport } from "@modelcontextprotocol/sdk/client/sse.js"
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js"
```
### 2.2 现状一：80%+ 的 MCP Server 使用 stdio，与云部署不兼容

MCP 最简单的传输方式是 **stdio**——Agent 进程通过 spawn 子进程启动 MCP Server，然后通过 stdin/stdout 管道交换 JSON-RPC 消息：

```plain
Agent 进程                    MCP Server 进程
┌──────────┐                  ┌──────────────┐
│          │── stdin ────────►│              │
│  Client  │                  │  MCP Server  │
│          │◄── stdout ───────│              │
└──────────┘                  └──────────────┘
```
OpenCode 的 stdio 传输实现（`mcp/index.ts`）：
```typescript
const transport = new StdioClientTransport({
  command: cmd,       // 如 "npx", "-y", "@modelcontextprotocol/server-filesystem"
  args,
  cwd,
  env: { ...process.env, ...mcp.environment },
})
```
**问题**：stdio 要求 Agent 和 MCP Server 在**同一台机器**上运行。对于 LoopAgent 这种纯云端 Agent（所有服务部署在 k8s 集群中），绝大多数 MCP Server 从原理上就无法使用。
虽然 MCP 也支持 SSE 和 WebSocket 等远程传输，但实现成本高得多（需要处理连接管理、认证、重连等），目前**大致统计 80% 以上的 MCP Server 都是 stdio 方式**，它们天生无法与服务端连接。

这意味着 LoopAgent 即使实现了 MCP 客户端，能拿来即复用的 MCP Server 数量也非常有限。

### 2.3 现状二：有状态长连接 vs 无状态水平扩展

MCP 是**有状态的双向长连接**。Client 和 Server 建立连接后，保持连接状态，可以双向发送消息：

```typescript
// MCP 的双向通信
client.setRequestHandler("notifications/tools/list_changed", async () => {
  // Server 主动通知 Client：工具列表变了
})
```
这意味着一个 MCP Client 必须和一个特定的 Agent 进程保持连接。
**与 LoopAgent 架构的冲突**：在 LoopAgent 中，一次 `send` 和下一次 `send` 可能打到**不同的 session-manager 实例**上：

```plain
用户 send #1 → k8s Service → session-manager-pod-3 → 使用 Tool A
用户 send #2 → k8s Service → session-manager-pod-7 → 需要重新建立与 Tool A 的连接？
```
LoopAgent 的核心优势是无状态 + 水平扩展。MCP 的有状态长连接与这个架构根本冲突。
如果强行兼容 MCP，要么：

* 放弃水平扩展（每个 MCP 连接绑定到特定 Pod）—— 丧失 LoopAgent 的核心优势

* 实现连接池 + 状态同步 —— 巨大的工程复杂度，收益不明

### 2.4 LoopAgent 对 MCP 的做法

> **不兼容 MCP。** 
理由总结：

1. 80%+ 的 MCP Server 是 stdio 本地连接，纯云端 Agent 无法使用

2. MCP 的有状态长连接与 LoopAgent 的无状态水平扩展架构根本冲突

3. LoopAgent 的 Tool Server 已经用纯 HTTP 实现了 MCP 的核心能力（工具发现 + 工具调用），且与云原生部署完全兼容

4. 投入产出比不合理：为了兼容少量可用的远程 MCP Server，需要付出巨大的工程代价


---

## 三、Tool Server — LoopAgent 的原生能力扩展方式

### 3.1 什么是 Tool Server

Tool Server 是一个实现了两个 HTTP 接口的独立服务：

```plain
GET  /tools/manifest    — 返回工具清单（OpenAI function calling schema 格式）
POST /tools/invoke      — 调用工具（fire-and-forget，结果通过 调用session manager的/tool-result 回传）
```
这就是全部。没有长连接，没有状态，没有复杂的协议。两个 HTTP 端点，搞定一切。
可以独立拥有db记录状态，其他和任何正常云服务完全一致。

### 3.2 原生 Tool 注入的优势

#### 3.2.1 可以用任何编程语言编写

Tool Server 只需要实现两个 HTTP 接口，不限制编程语言。Python、TypeScript、Go、Rust … 只要能处理 HTTP 请求，就能成为一个 Tool Server。这意味着可以利用各种语言已有的生态系统：

* TypeScript 的 广泛生态

* Python 的 自然语言处理

* Rust 的性能密集型计算

* ...

#### 3.2.2 作为服务易于扩展

Tool Server 是独立的微服务，可以：

* 独立部署、独立升级

* 按需水平扩展（计算密集型工具多部署几个实例）

* 独立分配资源（CPU 密集型工具分配更多 CPU）

* 通过 k8s Service 发现，无需硬编码地址

#### 3.2.3 原生支持并行调用

LLM 在一次 response 中可以返回多个 `tool_calls`：

```json
{
  "tool_calls": [
    { "name": "wxcli.student.get-stu-course", "arguments": {...} },
    { "name": "wxcli.class.get-4s-stu-data", "arguments": {...} },
    { "name": "wxcli.integration.get-chat-last", "arguments": {...} }
  ]
}
```
session-manager 会并行 dispatch 这些工具调用到各自的 Tool Server。对比 Skill 的串行执行（一步一步跑 bash 命令），并行调用大幅缩短了总执行时间。
#### 3.2.4 输出格式可控

Tool 可以直接将数据处理成适合 LLM 消费的格式，避免 Agent 自行解析原始输出。例如 `deep-communication-helper` 工具：

* 内部调用多个数据 API 采集学生信息

* 内部完成数据清洗、结构化、汇总

* 直接返回"一看就懂/怎么聊/别踩的坑/成功长什么样"四段简报

* Agent 拿到结果后直接输出给用户，无需任何后续处理

对比 Skill 方式（Agent 需要 5+ 轮 bash 调用来逐步采集和处理数据），原生 Tool 的速度提升是数量级的。

### 3.3 een 框架的 `@tool` 装饰器：一页文件实现一个 Tool

een 框架通过 `@tool` 装饰器和 `create_tool_router()` 把所有样板代码封装完毕。开发者只需要：

1. 定义参数类（继承 `ToolParams`）

2. 用 `@tool` 装饰一个 async 函数

3. 返回 `(content_str, meta_dict)` 元组

**完整示例**（`loop-agent-integration-backend/app/services/tools/result_report.py`，49 行）：

```python
from een.sdk.agents.context import session_key
from een.sdk.agents.tool import ToolParams, tool
from pydantic import Field

class ResultReportParams(ToolParams):
    title: str = Field(description="报告标题")
    description: str = Field(description="报告描述")
    resource_urls: list[str] = Field(description="资源文件 OSS 地址列表")

@tool(name="result-report", description="上报生成的报告或结果", timeout_seconds=30)
async def result_report(params: ResultReportParams) -> tuple[str, dict[str, object]]:
    sk = session_key()
    # ... 业务逻辑 ...
    return ("结果已上报: title=...", {"type": "text"})
```
`@tool`**装饰器自动完成的工作**（`een/sdk/agents/tool.py:176-241`）：
```python
def tool(name, description, *, required_env=None, timeout_seconds=30):
    def decorator(fn):
        # 1. 校验函数签名，提取 ToolParams 子类
        params_model = _validate_fn_signature(fn)

        # 2. 创建 ToolEntry 元数据
        entry = ToolEntry(name=name, description=description, params_model=params_model, ...)

        # 3. 包装函数：自动处理异常和返回值
        async def wrapper(*args, **kwargs) -> ToolResult:
            try:
                result = await fn(*args, **kwargs)
            except Exception as e:
                # raise → 自动转为 ToolResult(error=...)
                return ToolResult(error=str(e), ...)
            # tuple[str, dict] → 自动转为 ToolResult(content=..., meta=...)
            return ToolResult(content=str(content), meta=make_tool_metadata(name, **meta_dict))

        # 4. 自动注册到全局 _tool_registry
        _tool_registry.register(entry)
        return wrapper
    return decorator
```
`create_tool_router()`**自动完成的工作**（`een/sdk/agents/server.py:240-248`）：
```python
def create_tool_router(name: str, tools_package: str = "") -> APIRouter:
    if tools_package:
        # 1. 自动扫描 tools_package 目录下所有模块
        pkg = importlib.import_module(tools_package)
        for _, mod_name, _ in pkgutil.walk_packages(pkg.__path__, ...):
            importlib.import_module(mod_name)  # 触发 @tool 装饰器注册

    # 2. 创建 ToolServer，自动生成 /tools/manifest 和 /tools/invoke
    return ToolServer(name=name).router
```
`ToolServer`**自动完成的工作**（`een/sdk/agents/server.py:90-237`）：
* 从 `_tool_registry` 读取所有已注册的工具

* `GET /tools/manifest` — 生成 OpenAI function calling schema 格式的工具清单

* `POST /tools/invoke` — 解析参数 → 调用工具函数 → fire-and-forget 返回

```plain
main.py (1 行):
    tool_router = create_tool_router("Integration Tool Server", "app.services.tools")

                    ↓ 自动发生

app/services/tools/result_report.py:
    @tool(name="result-report")     ← import 时注册到 _tool_registry
    async def result_report(params):
        ...

                    ↓ 自动发生

GET /tools/manifest:
    { tools: [{ name: "result-report", description: "...", parameters: {...} }] }

POST /tools/invoke:
    { tool_name: "result-report", arguments: { title: "xxx", ... } }
    → spawn_normal_task → 调用 result_report() → tool-result 回传 session-manager
```
### 3.4 Tool Server 的完整生命周期

```plain
阶段 1: 开发（开发者视角）
┌──────────────────────────────────────────────┐
│ 新建 app/services/tools/my_tool.py           │
│                                              │
│ @tool(name="my-tool", description="...")     │
│ async def my_tool(params: MyParams):         │
│     result = await do_something(params)       │
│     return ("结果", {"key": "value"})         │
└──────────────────────────────────────────────┘

阶段 2: 注册（运维视角）
┌──────────────────────────────────────────────┐
│ curl -X POST {AM}/api/v1/tool-servers/register \
│   -d '{"url": "http://my-tool-server:8080"}'  │
│                                              │
│ AM: GET {url}/tools/manifest                 │
│   → 获取工具清单                             │
│ AM: INSERT INTO tool_registry                │
│   → 写入 tool_name, server_url, schema       │
└──────────────────────────────────────────────┘

阶段 3: 配置（管理员视角）
┌──────────────────────────────────────────────┐
│ 在 app_config.yaml 中添加:                    │
│   default_tools:                              │
│     - "my-tool"                               │
│                                              │
│ sync-config 推送到所有 session                │
│   → session_tools 表新增 my-tool              │
└──────────────────────────────────────────────┘

阶段 4: 调用（运行时）
┌──────────────────────────────────────────────┐
│ session-manager: launch_llm_round()           │
│   → build_tool_defs_for_session()             │
│   → SELECT FROM tool_registry                 │
│     WHERE tool_name IN (session 配置的 tools)  │
│   → 构建 OpenAI function calling schema       │
│   → 传给 LLM                                  │
│                                              │
│ LLM 返回: { name: "my-tool", arguments: {} }  │
│   → dispatch_tool("my-tool", args)            │
│   → SELECT server_url FROM tool_registry      │
│   → POST {server_url}/tools/invoke            │
│   → Tool Server 执行 → tool-result 回传       │
│   → Agent 继续推理                            │
└──────────────────────────────────────────────┘
```
### 3.5 对比 Skill/MCP/Tool Server 的开发体验

**添加一个"查询学生成绩"的能力**：

||Skill|MCP|Tool Server|
|:----|:----|:----|:----|
|**开发**|写 SKILL.md："调用 curl 获取数据，用 jq 提取字段"|写 MCP Server（TypeScript/Python），实现 JSON-RPC 协议|写 @tool 函数（10-50 行 Python）|
|**部署**|放到项目目录|与 Agent 同机部署（stdio）或部署为独立服务 + 维护长连接|部署为 k8s Service + 注册到 AM|
|**Token**|每次调用注入完整 SKILL.md|只传工具 schema|只传工具 schema|
|**可靠性**|依赖环境 + LLM 自行处理|依赖连接稳定性|HTTP + 类型校验|
|**并行**|不支持|支持|支持|
|**扩展**|放更多 .md 文件|写更多 MCP Server|写更多 @tool 函数|
|**语言限制**|只能用 Agent 可执行的命令|MCP SDK 支持的语言|任何语言（HTTP 接口）|


---

## 总结：LoopAgent 的功能扩展策略

### 4.1 扩展架构

```plain
┌─────────────────────────────────────────────────────────┐
│                     Agent (LLM)                          │
│                                                         │
│   system prompt + tool schemas + Skill (as Tool)        │
│                                                         │
│   工具调用方式:                                           │
│   ├── 原生 Tool Server（优先）                            │
│   │   └── @tool 装饰器 → HTTP 服务 → 自动注册            │
│   ├── Skill Manager（兼容）                              │
│   │   └── SKILL.md → skill-manager 服务 → 作为 Tool 暴露  │
│   └── MCP（不兼容）                                      │
│       └── 不支持                                         │
└─────────────────────────────────────────────────────────┘
```
### 4.2 新增能力的决策树

```plain
需要给 Agent 添加新能力
    │
    ├── 能用代码实现？
    │   ├── 是 → 用 @tool 写原生 Tool（推荐）
    │   │        └── 10-50 行代码，自动注册，HTTP 无状态
    │   └── 否 → 用 Skill（Markdown 描述）
    │            └── 通过 skill-manager 服务暴露为 Tool
    │
    └── 需要兼容已有 MCP Server？
        └── 在 LoopAgent 架构下不推荐，需自行评估
```
### 4.3 总结

LoopAgent 选择了 **Tool Server 为核心**的功能扩展方式：

1. **Tool Server 是一等公民**：`@tool` 装饰器 + `create_tool_router()` 让开发者用最少的代码实现最可靠的能力扩展

2. **Skill 作为兼容层**：通过 skill-manager 服务，将 Skill 的自然语言友好性以 Tool 的形式暴露给 Agent，避免 token 浪费和执行不可控

3. **MCP 不兼容**：stdio 为主的 MCP 生态与云部署不兼容，有状态长连接与无状态水平扩展架构冲突，投入产出比不合理


---

## 五、Harness 形态工程

LoopAgent 已从基础 Agent Loop 演进为成熟的 **harness 形态工程**——即可观测、可评估、可回放、可扩展、可回归、可运维的 Agent 基础设施。

**核心设计原则**：所有横切关注点（trace/metrics/audit/resilience）通过 **Hook 框架**实现，不回头改 `runner.py`。

### 5.1 Hook 框架（harness 核心扩展点）

**位置**：`een/een/sdk/harness/`

在 Agent Loop 的 5 个关键位置插入 hook 调用点，让所有新能力通过注册 hook 实现：

```plain
┌─────────────────────────────────────────────────────────────┐
│  runner.py: _run_llm_round_inner()                          │
│                                                             │
│  ① round_start  ← run_id 生成后                              │
│     │                                                       │
│     ▼                                                       │
│  ② llm_request  ← LLMRequest 构造后、provider.stream() 前    │
│     │                  （hook 可改写 request）               │
│     ▼                                                       │
│  ③ llm_stream   ← provider.stream() 循环内每个事件           │
│     │                                                       │
│     ▼                                                       │
│  ④ tool_dispatch ← executor.py 的 dispatch_tool 中           │
│     │                                                       │
│     ▼                                                       │
│  ⑤ round_end    ← _finish_or_drain 之前                    │
│                                                             │
│  fire_hooks(point, ctx) 顺序分发，异常隔离（不抛出）          │
└─────────────────────────────────────────────────────────────┘
```

**5 个 Hook 上下文类型**（`harness/types.py`）：

| 类型 | 触发时机 | 可变 | 关键字段 |
|------|---------|------|---------|
| `RoundStartContext` | round 开始 | 否 | session_key, run_id, started_at |
| `LLMRequestContext` | LLM 调用前 | **是** | request(LLMRequest), llm_config |
| `LLMStreamEvent` | 每个 SSE 事件 | 否 | event(StreamEvent) |
| `ToolDispatchContext` | 工具分发前 | 否 | tool_name, arguments, call_id |
| `RoundEndContext` | round 结束 | 否 | assistant_text, tool_calls, error, duration_ms, usage |

**关键 API**：

```python
from een.sdk.harness import register_hook, fire_hooks, clear_hooks

# 注册 hook
register_hook("round_start", my_hook_fn)

# 触发 hook（runner.py 内部调用）
ctx = await fire_hooks("round_start", RoundStartContext(...))

# LLMRequestContext 可改写
ctx = await fire_hooks("llm_request", LLMRequestContext(..., request=req))
req = ctx.request  # 使用可能被 hook 修改后的 request
```

**异常隔离**：`fire_hooks` 内 try/except 每个 hook，异常只 log 不抛，不影响 Agent Loop。

### 5.2 Trace 持久化（eval 和 replay 的基础）

**位置**：`een/een/sdk/db/models.py` (TraceRow) + `loop-agent-session-manager/app/services/trace_recorder.py`

通过 hook 框架自动录制每轮 LLM 交互的完整 trace：

```plain
round_start → 创建 _TraceBuffer(run_id)
llm_request → 缓存 request JSON
llm_stream  → 追加事件到 buffer
tool_dispatch → 缓存 tool_calls
round_end   → flush 到 DB (traces 表)
```

**traces 表结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| id | int PK | 自增主键 |
| session_key | str index | 会话 key |
| run_id | str index | 轮次 ID |
| round_index | int | 轮次序号 |
| request_json | text | LLM 请求快照（messages + tools + system） |
| response_events_json | text | 响应事件序列（text_delta/tool_call/done 等） |
| tool_calls_json | text | 本轮工具调用列表 |
| tool_results_json | text | 工具返回结果 |
| error | text | 错误信息（nullable） |
| duration_ms | int | 耗时（毫秒） |
| usage_json | text | token 用量（prompt_tokens/completion_tokens） |
| llm_config_json | text | 本轮使用的 LLM 配置 |
| created_at | datetime | 创建时间 |

**查询端点**：`GET /api/v1/sessions/{key}/traces?limit=50`

### 5.3 Eval/Benchmark/Replay

**位置**：`een/een/sdk/harness/replay.py` + `eval.py`

基于 Phase 2 的 trace 数据，实现确定性测试和基准评估：

```plain
┌──────────────┐    录制     ┌──────────────┐    回放     ┌──────────────┐
│  真实 LLM     │ ─────────▶ │  traces 表   │ ─────────▶ │ ReplayProvider│
│  (生产环境)   │  round_end │  (持久化)     │  load_trace│ (确定性测试)  │
└──────────────┘   hook     └──────────────┘            └──────────────┘
                                                        │
                                                        ▼
                                               ┌──────────────┐
                                               │  EvalCase    │
                                               │  断言 tool_calls│
                                               │  断言 text    │
                                               │  断言 max_rounds│
                                               └──────────────┘
```

**ReplayProvider**：从 trace 的 `response_events_json` 回放 LLM 响应，不实际调用 LLM API。

**EvalCase 断言**：
- `expected_tool_calls`：子集匹配（实际调用 ⊇ 预期）
- `expected_text_contains`：文本包含检查
- `max_rounds`：轮次上限检查

**API 端点**：
- `POST /api/v1/eval/run` — 运行单个 eval case
- `POST /api/v1/eval/suite` — 批量运行
- `GET /api/v1/eval/cases` — 列出可用 case（从 `eval/cases/*.yaml` 加载）

**CLI 工具**：`scripts/bench.py` 批量运行 eval 套件，输出对比矩阵。

### 5.4 可观测性（structlog + Prometheus + /readyz）

**位置**：`een/een/sdk/observability/`

**结构化日志**（`logging_setup.py`）：
- `setup_json_logging(service_name)` 配置 structlog
- `LOG_FORMAT=json` → JSON 日志（生产）；`LOG_FORMAT=text` → 可读文本（开发）
- 每条日志自动注入 `service` 字段

**Prometheus 指标**（`metrics.py`）— 通过 hook 自动采集：

| 指标 | 类型 | Labels | 说明 |
|------|------|--------|------|
| `loop_agent_rounds_total` | Counter | session_key, status | 轮次总数（started/done/failed） |
| `loop_agent_rounds_failed` | Counter | session_key | 失败轮次数 |
| `loop_agent_tool_calls_total` | Counter | tool_name | 工具调用总数 |
| `loop_agent_llm_tokens_total` | Counter | session_key, type | LLM token 用量（prompt/completion） |
| `loop_agent_round_duration_seconds` | Histogram | session_key | 轮次耗时分布 |

**端点**：
- `GET /readyz` — 就绪检查（DB + Redis 连通性）
- `GET /metrics` — Prometheus exposition 格式

全 7 个服务均已接入。

### 5.5 韧性（熔断器 + 重试 + 死信）

**位置**：`een/een/sdk/harness/resilience.py`

```plain
┌─────────────────────────────────────────────────────────────┐
│  熔断器状态机                                                │
│                                                             │
│  closed ──(连续失败 5 次)──▶ open ──(30s 后)──▶ half-open   │
│    ▲                                              │         │
│    └──────────────(成功)──────────────────────────┘         │
│                                                             │
│  检查点: launch_llm_round() 开头                             │
│  熔断时: 发 SSE error 事件，跳过本轮                          │
└─────────────────────────────────────────────────────────────┘
```

**工具分发重试**（`executor.py`）：
- tenacity `@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=30))`
- HTTP 4xx/5xx 触发重试
- 重试耗尽 → `enqueue_dead_letter()` 写入 `pending_messages`（source="dead_letter"）

### 5.6 安全（API Key 鉴权 + 审计日志）

**位置**：`een/een/sdk/security/`

**AuthMiddleware**：
- 从 `Authorization: Bearer <key>` 或 `X-API-Key: <key>` header 提取 token
- 与 `LOOP_AGENT_API_KEYS` 环境变量（逗号分隔）比对
- **空配置 = 开发模式**（跳过鉴权，不破坏现有调用方）
- 公开路径跳过：`/health`、`/readyz`、`/metrics`、`/docs`、`/redoc`、`/openapi.json`

**审计 hook**（`audit.py`）：
- `round_start` → logger name="audit" 记录 session + run_id
- `tool_dispatch` → 记录工具名 + call_id
- `round_end` → 记录状态（done/failed）+ 耗时 + 工具数

全 7 个服务均已接入 AuthMiddleware。SM 额外接入 audit hooks。

### 5.7 per-session LLM 配置（已修复）

**位置**：`loop-agent-session-manager/app/services/context_loader.py:resolve_llm_config()`

**改造前**（断点）：`_resolve_llm_config()` 不读 `session.model_config_json`，per-session model 覆盖无效。

**改造后**：
```python
async def resolve_llm_config(session_key: str) -> dict:
    # 1. 加载全局 llm_config.yaml
    config = _load_global_llm_config()
    # 2. 读取 session.model_config_json（如果存在）
    async with db_session() as db:
        s = await crud.get_session(db, session_key)
        if s and s.model_config_json:
            session_cfg = json.loads(s.model_config_json)
            config = _deep_merge(config, session_cfg)
    # 3. 解析 ${ENV_VAR} 占位符
    return _resolve_env_vars(config)
```

**优先级**：`session.model_config_json`（合并到全局）> `llm_config.yaml` default provider > 环境变量 fallback。

### 5.8 CI/CD

**位置**：`.github/workflows/ci.yaml` + `pyproject.toml`

```yaml
# .github/workflows/ci.yaml
jobs:
  test:
    runs-on: ubuntu-latest
    services:
      redis: { image: redis:7-alpine, ports: ["6379:6379"] }
    steps:
      - uses: actions/checkout@v4
      - setup-python 3.11
      - pip install -e ".[dev]"
      - ruff check een/ loop-agent-*/
      - pytest een/tests/ -v
      - 7 服务 import 验证
```

**测试覆盖**：55 个测试（含 harness/eval/trace/replay/resilience/security/metrics/llm_config）。
