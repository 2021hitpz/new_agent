// 通用类型定义（与 OpenAPI 对齐）

export interface ApiError {
  detail: string;
}

export interface OkResponse {
  ok: boolean;
}

export interface OkWithSessionsResponse extends OkResponse {
  cascaded_sessions?: number;
}

export interface SendResponse {
  ok: boolean;
  session_key: string;
  launched: boolean;
  status: 'running' | 'queued';
}

export interface NotifyResponse {
  ok: boolean;
  launched: boolean;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export type SessionStatus = 'idle' | 'running' | 'waiting';
export type SseState = 'disconnected' | 'connecting' | 'connected';
export type WorkerType = 'k8s' | 'local' | 'remote';
