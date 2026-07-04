// ChatStore —— 核心状态机，映射后端 Agent Loop 的 SSE 事件到 UI 状态

import { create } from 'zustand';
import { ChatAPI } from '../api/session-manager';
import { SessionSMAPI } from '../api/session-manager';
import type { Message, ToolCall, ImageAttachment } from '../types/session';
import type { TokenUsage, SessionStatus, SseState } from '../types/common';

interface ChatState {
  // 当前 session
  sessionKey: string | null;
  sessionStatus: SessionStatus;

  // 消息列表（正式消息，已完成的）
  messages: Message[];

  // 流式输出（当前轮次进行中的临时状态）
  streamingText: string;
  streamingThinking: string;
  currentRunId: string | null;
  currentTools: string[];

  // SSE 连接状态
  sseState: SseState;

  // 元数据
  lastUsage: TokenUsage | null;
  lastError: string | null;

  // pending 队列
  pendingCount: number;

  // 手动重连触发器（递增后触发 useSessionEvents 重连）
  reconnectCounter: number;

  // ==================== SSE 事件处理器 ====================

  handleHello: (sessionKey: string) => void;
  handleRoundStart: (runId: string, tools: string[]) => void;
  handleTextDelta: (content: string) => void;
  handleThinkingDelta: (content: string) => void;
  handleAssistantMessage: (
    content: string | null,
    toolCalls: ToolCall[],
    runId: string
  ) => void;
  handleRoundDone: (usage?: TokenUsage) => void;
  handleError: (error: string) => void;
  handleCompaction: (summary: string, tokensBefore: number) => void;

  // ==================== 生命周期 ====================

  setSession: (key: string | null) => void;
  setSseState: (state: SseState) => void;
  triggerReconnect: () => void;
  loadMessages: () => Promise<void>;
  alignAfterConnect: () => Promise<void>;
  sendMessage: (content: string, images?: ImageAttachment[]) => Promise<void>;
  loadPending: () => Promise<void>;
  reset: () => void;
}

export const useChatStore = create<ChatState>((set, get) => ({
  sessionKey: null,
  sessionStatus: 'idle',
  messages: [],
  streamingText: '',
  streamingThinking: '',
  currentRunId: null,
  currentTools: [],
  sseState: 'disconnected',
  lastUsage: null,
  lastError: null,
  pendingCount: 0,
  reconnectCounter: 0,

  // ==================== SSE 事件处理器 ====================

  handleHello: (_sessionKey) => {
    // 仅首次连接触发（重连不发 hello）。
    // sseState 与消息对齐改由 useSessionEvents 的 onopen 统一处理，避免重复 loadMessages。
    set({ sseState: 'connected', lastError: null });
  },

  handleRoundStart: (runId, tools) => {
    set({
      sessionStatus: 'running',
      streamingText: '',
      streamingThinking: '',
      currentRunId: runId,
      currentTools: tools,
      lastError: null,
    });
  },

  handleTextDelta: (content) => {
    set((s) => ({ streamingText: s.streamingText + content }));
  },

  handleThinkingDelta: (content) => {
    set((s) => ({ streamingThinking: s.streamingThinking + content }));
  },

  handleAssistantMessage: (content, toolCalls, _runId) => {
    const state = get();

    // 如果有流式文本，将其作为正式 assistant 消息追加
    if (content || state.streamingText) {
      const newMessage: Message = {
        seq: state.messages.length > 0 ? state.messages[state.messages.length - 1].seq + 1 : 1,
        role: 'assistant',
        content: content ?? state.streamingText,
        tool_calls: toolCalls.length > 0 ? toolCalls : null,
        tool_call_id: null,
        is_compaction: false,
        attachments: null,
      };
      set((s) => ({ messages: [...s.messages, newMessage] }));
    }

    // 清空流式状态
    // 有 tool_calls → waiting；无 → idle
    set({
      streamingText: '',
      streamingThinking: '',
      sessionStatus: toolCalls.length > 0 ? 'waiting' : 'idle',
    });
  },

  handleRoundDone: (usage) => {
    if (usage) {
      set({ lastUsage: usage });
    }
  },

  handleError: (error) => {
    set({
      lastError: error,
      sessionStatus: 'idle',
      streamingText: '',
      streamingThinking: '',
    });
  },

  handleCompaction: (_summary, _tokensBefore) => {
    // 插入压缩标记 banner
    const state = get();
    const compactionMessage: Message = {
      seq: state.messages.length > 0 ? state.messages[state.messages.length - 1].seq + 1 : 1,
      role: 'compaction',
      content: `历史已压缩（压缩前 ${_tokensBefore} tokens）`,
      tool_calls: null,
      tool_call_id: null,
      is_compaction: true,
      attachments: null,
    };
    set((s) => ({ messages: [...s.messages, compactionMessage] }));
    // 重新加载消息以对齐
    get().loadMessages();
  },

  // ==================== 生命周期 ====================

  setSession: (key) => {
    if (key !== get().sessionKey) {
      set({
        sessionKey: key,
        messages: [],
        streamingText: '',
        streamingThinking: '',
        currentRunId: null,
        currentTools: [],
        sessionStatus: 'idle',
        lastUsage: null,
        lastError: null,
        pendingCount: 0,
        sseState: 'disconnected',
      });
    }
  },

  setSseState: (state) => set({ sseState: state }),

  triggerReconnect: () => set((s) => ({ reconnectCounter: s.reconnectCounter + 1 })),

  loadMessages: async () => {
    const key = get().sessionKey;
    if (!key) return;
    try {
      const [messages, pending] = await Promise.all([
        SessionSMAPI.getMessages(key),
        SessionSMAPI.getPending(key),
      ]);
      set({ messages, pendingCount: pending.length });
    } catch (e) {
      console.error('加载消息失败:', e);
    }
  },

  alignAfterConnect: async () => {
    // SSE 连接建立后对齐状态：读 session status（解决断线期间 agent 已完成、前端卡 running）+ 拉取消息。
    // 首次连接与重连都触发；重连的错过事件由 Redis Stream 续读补回。
    const key = get().sessionKey;
    if (!key) return;
    try {
      const detail = await SessionSMAPI.get(key);
      set({ sessionStatus: detail.status });
    } catch (e) {
      console.error('对齐 session 状态失败:', e);
    }
    await get().loadMessages();
  },

  sendMessage: async (content, images) => {
    const key = get().sessionKey;
    if (!key || !content.trim()) return;
    // 前置检查：SSE 未连接时不发送，避免消息发出但收不到事件
    if (get().sseState !== 'connected') {
      set({ lastError: 'SSE 未连接，请稍候' });
      return;
    }

    const atts = images && images.length > 0 ? images : null;
    // 立即追加用户消息到 UI
    const userMessage: Message = {
      seq: get().messages.length > 0 ? get().messages[get().messages.length - 1].seq + 1 : 1,
      role: 'user',
      content: content.trim(),
      tool_calls: null,
      tool_call_id: null,
      is_compaction: false,
      attachments: atts,
    };
    set((s) => ({ messages: [...s.messages, userMessage] }));

    // 发送到后端
    try {
      const result = await ChatAPI.send(key, content.trim(), 'send', images);
      if (result.launched) {
        set({ sessionStatus: 'running' });
      }
      // 如果是 queued，消息会进入 pending，不改变状态
    } catch (e) {
      set({ lastError: (e as Error).message });
    }
  },

  loadPending: async () => {
    const key = get().sessionKey;
    if (!key) return;
    try {
      const pending = await SessionSMAPI.getPending(key);
      set({ pendingCount: pending.length });
    } catch {
      // 忽略
    }
  },

  reset: () =>
    set({
      sessionKey: null,
      sessionStatus: 'idle',
      messages: [],
      streamingText: '',
      streamingThinking: '',
      currentRunId: null,
      currentTools: [],
      sseState: 'disconnected',
      lastUsage: null,
      lastError: null,
      pendingCount: 0,
      reconnectCounter: 0,
    }),
}));
