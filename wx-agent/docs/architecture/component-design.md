# 核心组件设计

## 聊天页组件树

```
ChatPage
├── SessionList                 # 左侧 session 列表
│   └── SessionItem             # 单条 session（key + status badge）
├── MessageStream               # 消息流（核心区域）
│   ├── SessionStatusBar        # 顶部状态栏（idle/running/waiting + SSE 状态）
│   ├── ThinkingPanel           # 思考过程（可折叠，仅流式输出时显示）
│   ├── MessageItem[]           # 消息列表
│   │   ├── UserMessage         # 用户消息
│   │   ├── AssistantMessage    # assistant 消息（Markdown 渲染）
│   │   │   └── MarkdownRenderer
│   │   │       └── CodeBlock   # 代码块（高亮 + 复制）
│   │   ├── ToolMessage         # 工具结果消息
│   │   └── CompactionBanner    # 历史压缩标记
│   ├── StreamingMessage        # 流式输出中的临时消息（running 时显示）
│   │   └── MarkdownRenderer
│   └── ToolCallCard[]          # 当前轮次的工具调用卡片
└── MessageInput                # 底部输入框
```

## 核心组件 Props / State

### ChatPage

```typescript
interface ChatPageProps {
  // 从路由参数获取
  sessionKey?: string;
}

// 内部状态由 chatStore 管理，组件仅负责编排
function ChatPage({ sessionKey }: ChatPageProps) {
  const { setSession, sseState } = useChatStore();
  // SSE Hook 自动管理连接生命周期
  useSessionEvents(sessionKey);
}
```

### SessionList

```typescript
interface SessionListProps {
  sessions: SessionListItem[];
  currentKey: string | null;
  onSelect: (key: string) => void;
  loading: boolean;
}
```

- 使用 Ant Design `List` + `Badge`
- 状态用 `StatusBadge` 组件渲染（idle 灰 / running 蓝 / waiting 橙）
- 支持按 account_id 过滤

### MessageStream

```typescript
interface MessageStreamProps {
  messages: Message[];
  streamingText: string;
  streamingThinking: string;
  sessionStatus: 'idle' | 'running' | 'waiting';
  sseState: 'disconnected' | 'connecting' | 'connected';
  lastError: string | null;
}
```

- 自动滚动到底部（`useRef` + `scrollIntoView`）
- 流式输出时显示 `StreamingMessage`（带打字光标动画）
- `running` 状态显示 `ThinkingPanel`（如果有 `streamingThinking`）
- 消息按 `seq` 排序

### MessageItem

```typescript
interface MessageItemProps {
  message: Message;
  // tool 消息需要关联的 tool_call 信息
  toolCall?: ToolCall;
}
```

根据 `message.role` 渲染不同组件：

| role | 组件 | 渲染方式 |
|------|------|---------|
| `user` | UserMessage | 蓝色气泡，右对齐 |
| `assistant` | AssistantMessage | Markdown 渲染，左对齐；有 `tool_calls` 时附带 ToolCallCard |
| `tool` | ToolMessage | 灰色卡片，显示工具名 + 结果（JSON 折叠） |
| `compaction` | CompactionBanner | 黄色横幅，"历史已压缩 N tokens" |

### ToolCallCard

```typescript
interface ToolCallCardProps {
  toolCall: ToolCall;
  result?: string;           // tool 消息的 content（可能尚未返回）
  isError?: boolean;
  loading?: boolean;         // 等待结果中
}
```

- Ant Design `Collapse` 折叠卡片
- 头部：工具名 + 状态图标（⏳ loading / ✓ done / ✗ error）
- 展开后：
  - `参数`（JSON 格式化）
  - `结果`（JSON 或纯文本）
- `loading=true` 时显示 Spin

### MessageInput

```typescript
interface MessageInputProps {
  onSend: (content: string) => void;
  disabled: boolean;          // running/waiting 时禁用
  placeholder?: string;
}
```

- Ant Design `Input.TextArea` + 发送按钮
- `Enter` 发送，`Shift+Enter` 换行
- `disabled` 时输入框变灰，显示 "Agent 运行中..."
- 发送后清空输入框

### SessionStatusBar

```typescript
interface SessionStatusBarProps {
  status: 'idle' | 'running' | 'waiting';
  sseState: 'disconnected' | 'connecting' | 'connected';
  lastUsage?: TokenUsage | null;
}
```

- 顶部固定栏
- 左侧：Session key + StatusBadge
- 右侧：SSE 连接状态 + Token 用量
- `running` 时显示动画进度条

### ThinkingPanel

```typescript
interface ThinkingPanelProps {
  content: string;            // streamingThinking
  collapsed: boolean;
  onToggle: () => void;
}
```

- 默认折叠
- 展开后显示思考过程文本（灰色斜体）
- 流式输出时自动展开

## 通用组件

### StatusBadge

```typescript
interface StatusBadgeProps {
  status: 'idle' | 'running' | 'waiting' | 'disconnected' | 'connecting' | 'connected';
  size?: 'small' | 'default';
}
```

| status | 颜色 | 文本 |
|--------|------|------|
| idle | default | 空闲 |
| running | processing | 运行中 |
| waiting | warning | 等待工具 |
| disconnected | error | 未连接 |
| connecting | warning | 连接中 |
| connected | success | 已连接 |

### JsonViewer

```typescript
interface JsonViewerProps {
  data: unknown;
  collapsed?: boolean | number;
  copyable?: boolean;
}
```

- 递归渲染 JSON
- 支持折叠/展开
- 支持复制到剪贴板

### MarkdownRenderer

```typescript
interface MarkdownRendererProps {
  content: string;
}
```

- 使用 `react-markdown` + `remark-gfm`
- 代码块用 `CodeBlock` 渲染
- 表格、列表、链接等 GFM 特性

### CodeBlock

```typescript
interface CodeBlockProps {
  language: string;
  code: string;
}
```

- `react-syntax-highlighter` 高亮
- 右上角复制按钮
- 支持常见语言（python / typescript / json / bash / yaml）

### FileBrowser

```typescript
interface FileBrowserProps {
  workerUrl: string;
  initialPath?: string;
  onFileSelect?: (path: string, content: string) => void;
}
```

- 双栏布局：左侧目录树 + 右侧文件内容
- 目录树：`GET /fs/list` 递归加载
- 文件内容：`POST /fs/read`
- 支持面包屑导航

## Worker 页组件

```
WorkersPage
├── WorkerList                  # Worker 列表表格
└── WorkerDetail                # 选中 Worker 后展开
    ├── FileBrowser             # 文件浏览器
    └── ProcessList             # 进程列表
```
