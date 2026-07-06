// SSE 事件类型定义（与 sse-protocol.md 对齐）

import type { TokenUsage } from './common';
import type { ToolCall as SessionToolCall } from './session';

// hello 是命名事件，其余 7 种是默认 message 事件

export interface HelloEvent {
  type: 'hello';
  session_key: string;
}

export interface RoundStartEvent {
  type: 'round_start';
  run_id: string;
  tools: string[];
  started_at?: number;
}

export interface TextDeltaEvent {
  type: 'text_delta';
  content: string;
  run_id: string;
}

export interface ThinkingDeltaEvent {
  type: 'thinking_delta';
  content: string;
  run_id: string;
}

export interface AssistantMessageEvent {
  type: 'assistant_message';
  content: string | null;
  tool_calls: SessionToolCall[];
  run_id: string;
}

export interface RoundDoneEvent {
  type: 'round_done';
  run_id: string;
  usage?: TokenUsage;
  duration_ms?: number;
}

export interface ErrorEvent {
  type: 'error';
  error: string;
  run_id: string;
}

export interface CompactionEvent {
  type: 'compaction';
  summary: string;
  tokens_before: number;
}

// 所有 SSE 事件的联合类型
export type SseEvent =
  | HelloEvent
  | RoundStartEvent
  | TextDeltaEvent
  | ThinkingDeltaEvent
  | AssistantMessageEvent
  | RoundDoneEvent
  | ErrorEvent
  | CompactionEvent;

// 重用 session.ts 中的 ToolCall 类型
export type { SessionToolCall as ToolCall };
