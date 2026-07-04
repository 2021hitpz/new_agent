// 常量定义

// 后端服务端口
export const PORTS = {
  AM: 28080,
  SM: 28081,
  WORKER: 28082,
  CTS: 38083,
  MTS: 38084,
  QW: 38085,
  SKILL: 38086,
} as const;

// API 前缀（开发环境通过 Vite proxy）
export const API_PREFIX = {
  AM: '/api-am/api/v1',
  SM: '/api-sm/api/v1',
  WORKER: '/api-worker',
  SKILL: '/api-skill/api/v1',
} as const;

// SSE 重连退避时间（毫秒）
export const RECONNECT_DELAYS = [1000, 2000, 4000, 8000, 16000, 30000];

// Session 状态映射
export const SESSION_STATUS_TEXT: Record<string, string> = {
  idle: '空闲',
  running: '运行中',
  waiting: '等待工具',
};

export const SESSION_STATUS_COLOR: Record<string, string> = {
  idle: 'default',
  running: 'processing',
  waiting: 'warning',
};

export const SSE_STATE_TEXT: Record<string, string> = {
  disconnected: '未连接',
  connecting: '连接中',
  connected: '已连接',
};

export const SSE_STATE_COLOR: Record<string, string> = {
  disconnected: 'error',
  connecting: 'warning',
  connected: 'success',
};

// 消息角色
export const MESSAGE_ROLE_TEXT: Record<string, string> = {
  user: '用户',
  assistant: '助手',
  tool: '工具',
  compaction: '压缩',
};
