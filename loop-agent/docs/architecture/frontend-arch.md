# LoopAgent 前端架构

## 技术选型

| 领域 | 选型 | 说明 |
|------|------|------|
| 框架 | React 18 | 函数组件 + Hooks |
| 语言 | TypeScript 5 | 严格模式 |
| 构建 | Vite 5 | 开发热更新 + 生产构建 |
| UI 库 | Ant Design 5 | 企业级组件库 |
| 状态管理 | Zustand 4 | 轻量、无 Provider、支持 SSE 流式更新 |
| 路由 | React Router v6 | 嵌套路由 |
| HTTP | axios | 拦截器统一错误处理 |
| SSE | EventSource（浏览器原生） | 命名事件 + 默认消息分发 |
| Markdown | react-markdown + remark-gfm | 渲染 assistant 消息 |
| 代码高亮 | react-syntax-highlighter | 代码块高亮 |

## 目录结构

```
loop-agent-console/
├── package.json
├── tsconfig.json
├── vite.config.ts                # 7 个后端服务 proxy
├── index.html
└── src/
    ├── main.tsx                  # 入口
    ├── App.tsx                   # 路由 + Layout
    ├── api/                      # API Client 层
    │   ├── client.ts             # axios 实例（am/sm/skill + createWorkerClient）
    │   ├── account-manager.ts    # AM: Account/Session/ToolServer/Worker/Config
    │   ├── session-manager.ts    # SM: Chat + messages/pending
    │   ├── worker.ts             # Worker: /fs/* + /process/* + /api/env
    │   └── skill-manager.ts      # Skill: list/get/install
    ├── hooks/
    │   ├── useSessionEvents.ts   # SSE Hook（EventSource + 指数退避重连）
    │   ├── useSessionList.ts
    │   └── useApi.ts             # 通用请求 Hook
    ├── stores/                   # Zustand
    │   ├── chatStore.ts          # 核心：session/messages/streamingText/sseState
    │   ├── sessionStore.ts
    │   ├── accountStore.ts
    │   ├── toolStore.ts
    │   ├── workerStore.ts
    │   └── skillStore.ts
    ├── pages/
    │   ├── ChatPage/             # 聊天页（核心）
    │   ├── AccountsPage/
    │   ├── SessionsPage/
    │   ├── ToolsPage/
    │   ├── WorkersPage/
    │   ├── ToolServersPage/
    │   ├── SkillsPage/
    │   └── ConfigSyncPage/
    ├── components/               # 通用组件
    │   ├── Layout.tsx
    │   ├── JsonViewer.tsx
    │   ├── MarkdownRenderer.tsx
    │   ├── CodeBlock.tsx
    │   ├── StatusBadge.tsx
    │   └── ErrorBoundary.tsx
    ├── types/                    # TypeScript 类型（与 OpenAPI 对齐）
    │   ├── sse.ts
    │   ├── session.ts
    │   ├── account.ts
    │   ├── tool.ts
    │   ├── worker.ts
    │   └── common.ts
    └── utils/
        ├── request.ts            # axios 封装
        ├── sse.ts                # SSE 工具
        ├── format.ts             # 格式化工具
        └── constants.ts          # 常量（端口/URL/枚举）
```

## Vite Proxy 配置

开发环境下，前端通过 Vite proxy 将请求转发到 7 个后端服务，避免 CORS 问题。

| 前缀 | 后端服务 | 端口 | rewrite |
|------|---------|------|---------|
| `/api-am` | Account Manager | 28080 | 去掉 `/api-am` |
| `/api-sm` | Session Manager | 28081 | 去掉 `/api-sm` |
| `/api-worker` | Worker | 28082 | 去掉 `/api-worker` |
| `/api-skill` | Skill Manager | 38086 | 去掉 `/api-skill` |
| `/api-cts` | Core Tool Server | 38083 | 去掉 `/api-cts` |
| `/api-mts` | Misc Tool Server | 38084 | 去掉 `/api-mts` |
| `/api-qw` | Integration Backend | 38085 | 去掉 `/api-qw` |

```typescript
// vite.config.ts
server: {
  proxy: {
    '/api-am':    { target: 'http://127.0.0.1:28080', rewrite: p => p.replace(/^\/api-am/, '') },
    '/api-sm':    { target: 'http://127.0.0.1:28081', rewrite: p => p.replace(/^\/api-sm/, '') },
    '/api-worker':{ target: 'http://127.0.0.1:28082', rewrite: p => p.replace(/^\/api-worker/, '') },
    '/api-skill': { target: 'http://127.0.0.1:38086', rewrite: p => p.replace(/^\/api-skill/, '') },
    '/api-cts':   { target: 'http://127.0.0.1:38083', rewrite: p => p.replace(/^\/api-cts/, '') },
    '/api-mts':   { target: 'http://127.0.0.1:38084', rewrite: p => p.replace(/^\/api-mts/, '') },
    '/api-qw':    { target: 'http://127.0.0.1:38085', rewrite: p => p.replace(/^\/api-qw/, '') },
  }
}
```

> **注意**: SSE 端点在 AM（28080），不是 SM。EventSource 连接 `/api-am/api/v1/sessions/{key}/events`。
> 而 send/tool-result/notify 走 `/api-sm/api/v1/sessions/{key}/...`。

## API Client 层

4 个 axios 实例：

```typescript
// src/api/client.ts
import axios from 'axios';

export const amClient    = axios.create({ baseURL: '/api-am/api/v1' });
export const smClient    = axios.create({ baseURL: '/api-sm/api/v1' });
export const skillClient = axios.create({ baseURL: '/api-skill/api/v1' });

// Worker 是动态的（每个 session 可能不同 worker_url），按需创建
export function createWorkerClient(workerUrl: string) {
  // 开发环境通过 proxy，生产环境直接用 worker_url
  const base = workerUrl.includes('127.0.0.1') || workerUrl.includes('localhost')
    ? '/api-worker'
    : workerUrl;
  return axios.create({ baseURL: base });
}
```

统一错误拦截器：

```typescript
function setupInterceptor(client: AxiosInstance) {
  client.interceptors.response.use(
    res => res,
    err => {
      const detail = err.response?.data?.detail || err.message;
      return Promise.reject(new Error(detail));
    }
  );
}
```

## Zustand 状态管理

### chatStore（核心状态机）

```typescript
interface ChatState {
  // 当前 session
  sessionKey: string | null;
  sessionStatus: 'idle' | 'running' | 'waiting';

  // 消息
  messages: Message[];

  // 流式输出（当前轮次）
  streamingText: string;
  streamingThinking: string;
  currentRunId: string | null;

  // SSE 状态
  sseState: 'disconnected' | 'connecting' | 'connected';

  // 元数据
  lastUsage: TokenUsage | null;
  lastError: string | null;

  // Actions（由 SSE 事件触发）
  handleHello: (sessionKey: string) => void;
  handleRoundStart: (runId: string, tools: string[]) => void;
  handleTextDelta: (content: string) => void;
  handleThinkingDelta: (content: string) => void;
  handleAssistantMessage: (msg) => void;
  handleRoundDone: (usage?) => void;
  handleError: (error: string) => void;
  handleCompaction: (summary, tokensBefore) => void;

  // 生命周期
  setSession: (key: string) => void;
  loadMessages: () => Promise<void>;
  sendMessage: (content: string) => Promise<void>;
  reset: () => void;
}
```

### 状态机映射

```
SSE 事件 → chatStore 状态变化:
  hello              → sseState = 'connected'
  round_start        → sessionStatus = 'running', 清空 streamingText/streamingThinking
  text_delta         → streamingText += content
  thinking_delta     → streamingThinking += content
  round_done         → lastUsage = usage
  assistant_message  → 追加正式消息到 messages; 有 tool_calls → 'waiting'; 无 → 'idle'
  error              → lastError = error, sessionStatus = 'idle'
  compaction         → 插入压缩标记 banner
```

## 路由设计

```typescript
// src/App.tsx
<Routes>
  <Route path="/" element={<Layout />}>
    <Route index element={<Navigate to="/chat" />} />
    <Route path="chat" element={<ChatPage />} />
    <Route path="chat/:sessionKey" element={<ChatPage />} />
    <Route path="accounts" element={<AccountsPage />} />
    <Route path="sessions" element={<SessionsPage />} />
    <Route path="tools" element={<ToolsPage />} />
    <Route path="tool-servers" element={<ToolServersPage />} />
    <Route path="workers" element={<WorkersPage />} />
    <Route path="skills" element={<SkillsPage />} />
    <Route path="config" element={<ConfigSyncPage />} />
  </Route>
</Routes>
```

| 路由 | 页面 | 说明 |
|------|------|------|
| `/chat` | ChatPage | 聊天页（核心），可带 `/:sessionKey` 直接打开 session |
| `/accounts` | AccountsPage | Account CRUD + 环境变量 |
| `/sessions` | SessionsPage | Session CRUD + Fork + 详情 |
| `/tools` | ToolsPage | 工具注册表 + 工具组树 |
| `/tool-servers` | ToolServersPage | Tool Server 注册 |
| `/workers` | WorkersPage | Worker 列表 + 文件浏览器 |
| `/skills` | SkillsPage | Skill 列表 + SKILL.md |
| `/config` | ConfigSyncPage | 配置同步 |

## 构建部署

```bash
# 开发
make console-install   # npm install
make console-dev       # vite dev → http://localhost:5173

# 生产构建
make console-build     # vite build → loop-agent-console/dist/
```

生产环境部署时，将 `dist/` 静态文件托管在任意 HTTP 服务器，axios baseURL 改为绝对地址（AM/SM/Skill/Worker 的实际 URL）。
