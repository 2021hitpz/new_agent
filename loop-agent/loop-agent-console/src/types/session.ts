// Session 相关类型（与 OpenAPI Session schemas 对齐）

import type { SessionStatus } from './common';

export interface CreateSessionReq {
  account_id: number;
  name?: string;
  worker_url?: string;
  model_settings?: Record<string, unknown>;
  env_vars?: Record<string, string>;
  tools?: string[];
  system_prompt?: string;
}

export interface SessionSummary {
  key: string;
  account_id: number;
  worker_url: string | null;
  status: SessionStatus;
}

export interface SessionListItem {
  key: string;
  account_id: number;
  name?: string | null;
  status: string;
  worker_url: string | null;
  cutoff_seq: number;
}

export interface SessionDetailAM {
  key: string;
  account_id: number;
  name?: string | null;
  status: SessionStatus;
  worker_url: string | null;
  model_config: Record<string, unknown> | null;
  cutoff_seq: number;
  env_vars: Record<string, string>;
  tools: string[];
}

// SM 端精简版
export interface SessionDetailSM {
  key: string;
  account_id: number;
  status: SessionStatus;
  worker_url: string | null;
  model_config: Record<string, unknown> | null;
  cutoff_seq: number;
}

export interface UpdateSessionConfigReq {
  worker_url?: string;
  model_settings?: Record<string, unknown>;
  tools?: string[];
  env_vars?: Record<string, string>;
  name?: string;
}

export interface ForkResponse {
  key: string;
  forked_from: string;
}

export interface ToolCall {
  id: string;
  type: string;
  function: {
    name: string;
    arguments: string;
  };
}

// 图片附件（base64 data URI 直传）
export interface ImageAttachment {
  type: 'image';
  id?: string;
  name?: string;
  data: string; // data URI: "data:image/png;base64,..."
  mime_type: string | null;
}

export interface Message {
  seq: number;
  role: 'user' | 'assistant' | 'tool' | 'compaction';
  content: string | null;
  tool_calls: ToolCall[] | null;
  tool_call_id: string | null;
  is_compaction: boolean;
  attachments: ImageAttachment[] | null;
}

export interface PendingMessage {
  id: number;
  source: 'send' | 'notify' | 'compact';
  content: string;
  created_at: string;
}

export interface ToolResultReq {
  call_id: string;
  run_id: string;
  session_key?: string;
  content: string;
  is_error?: boolean;
}
