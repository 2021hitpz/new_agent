// ChatStore —— 核心状态机，映射后端 Agent Loop 的 SSE 事件到 UI 状态

import { create } from 'zustand';
import { ChatAPI } from '../api/session-manager';
import { SessionSMAPI } from '../api/session-manager';
import type { Message, ToolCall, ImageAttachment } from '../types/session';
import type { TokenUsage, SessionStatus, SseState } from '../types/common';

// ==================== 统计类型 ====================

export interface CurrentRoundStats {
  runId: string | null;
  startedAt: number | null;       // 后端毫秒时间戳
  durationMs: number | null;      // round_done 后填充
  estimatedTokens: number;        // 流式估算（字符数/4）
  completionTokens: number | null;// round_done 真实值
  promptTokens: number | null;
  currentSpeed: number;           // 实时 tokens/s
  finalSpeed: number | null;      // round_done 后平均速度
  toolsCount: number;
}

export interface CumulativeStats {
  totalRounds: number;
  totalPromptTokens: number;
  totalCompletionTokens: number;
  totalTokens: number;
  totalDurationMs: number;
  totalToolCalls: number;
}

export interface RoundRecord {
  index: number;
  completionTokens: number | null;
  estimatedTokens: number;
  durationMs: number | null;
  speed: number | null;
  toolsCount: number;
}

const initialCurrentRound: CurrentRoundStats = {
  runId: null,
  startedAt: null,
  durationMs: null,
  estimatedTokens: 0,
  completionTokens: null,
  promptTokens: null,
  currentSpeed: 0,
  finalSpeed: null,
  toolsCount: 0,
};

const initialCumulative: CumulativeStats = {
  totalRounds: 0,
  totalPromptTokens: 0,
  totalCompletionTokens: 0,
  totalTokens: 0,
  totalDurationMs: 0,
  totalToolCalls: 0,
};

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

  // 统计指标
  currentRound: CurrentRoundStats;
  cumulative: CumulativeStats;
  roundsHistory: RoundRecord[];

  // pending 队列
  pendingCount: number;

  // 手动重连触发器（递增后触发 useSessionEvents 重连）
  reconnectCounter: number;

  // ==================== SSE 事件处理器 ====================

  handleHello: (sessionKey: string) => void;
  handleRoundStart: (runId: string, tools: string[], startedAt?: number) => void;
  handleTextDelta: (content: string) => void;
  handleThinkingDelta: (content: string) => void;
  handleAssistantMessage: (
    content: string | null,
    toolCalls: ToolCall[],
    runId: string
  ) => void;
  handleRoundDone: (usage?: TokenUsage, durationMs?: number) => void;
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

// 流式文本节流：用 rAF 批量 flush text_delta，避免每 token 触发 set →
// MessageStream 重渲染 → ReactMarkdown 重新解析整个累积文本（主线程瓶颈）。
// 同一帧内的多个 delta 合并为一次 set，对齐浏览器渲染周期；长文本时浏览器
// 自动降帧，不会积压。
let _pendingDelta = '';
let _rafId: number | null = null;

function _flushDelta() {
  _rafId = null;
  const delta = _pendingDelta;
  _pendingDelta = '';
  if (!delta) return;
  useChatStore.setState((s) => {
    const streamingText = s.streamingText + delta;
    const estimatedTokens = Math.max(1, Math.floor(streamingText.length / 4));
    const now = Date.now();
    let currentSpeed = s.currentRound.currentSpeed;
    // 仅在距 startedAt > 300ms 时更新速度，避免初期波动
    if (s.currentRound.startedAt && now - s.currentRound.startedAt > 300) {
      const elapsedSec = (now - s.currentRound.startedAt) / 1000;
      currentSpeed = elapsedSec > 0 ? Math.round(estimatedTokens / elapsedSec) : 0;
    }
    return {
      streamingText,
      currentRound: { ...s.currentRound, estimatedTokens, currentSpeed },
    };
  });
}

function _clearPendingDelta() {
  _pendingDelta = '';
  if (_rafId !== null) {
    cancelAnimationFrame(_rafId);
    _rafId = null;
  }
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
  currentRound: { ...initialCurrentRound },
  cumulative: { ...initialCumulative },
  roundsHistory: [],
  pendingCount: 0,
  reconnectCounter: 0,

  // ==================== SSE 事件处理器 ====================

  handleHello: (_sessionKey) => {
    // 仅首次连接触发（重连不发 hello）。
    // sseState 与消息对齐改由 useSessionEvents 的 onopen 统一处理，避免重复 loadMessages。
    set({ sseState: 'connected', lastError: null });
  },

  handleRoundStart: (runId, tools, startedAt) => {
    _clearPendingDelta();
    set({
      sessionStatus: 'running',
      streamingText: '',
      streamingThinking: '',
      currentRunId: runId,
      currentTools: tools,
      lastError: null,
      currentRound: {
        runId: runId,
        startedAt: startedAt ?? Date.now(),
        durationMs: null,
        estimatedTokens: 0,
        completionTokens: null,
        promptTokens: null,
        currentSpeed: 0,
        finalSpeed: null,
        toolsCount: 0,
      },
    });
  },

  handleTextDelta: (content) => {
    _pendingDelta += content;
    if (_rafId !== null) return; // 已调度，等本帧 flush
    _rafId = requestAnimationFrame(_flushDelta);
  },

  handleThinkingDelta: (content) => {
    set((s) => ({ streamingThinking: s.streamingThinking + content }));
  },

  handleAssistantMessage: (content, toolCalls, _runId) => {
    _clearPendingDelta(); // 丢弃未 flush 的 delta（content 含完整文本）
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

    const toolsCount = toolCalls.length;
    // 清空流式状态 + 累加工具调用数
    set((s) => ({
      streamingText: '',
      streamingThinking: '',
      sessionStatus: toolsCount > 0 ? 'waiting' : 'idle',
      currentRound: {
        ...s.currentRound,
        toolsCount: s.currentRound.toolsCount + toolsCount,
      },
      cumulative: {
        ...s.cumulative,
        totalToolCalls: s.cumulative.totalToolCalls + toolsCount,
      },
    }));
  },

  handleRoundDone: (usage, durationMs) => {
    set((s) => {
      const completionTokens = usage?.completion_tokens ?? null;
      const promptTokens = usage?.prompt_tokens ?? null;
      const tokenCount = completionTokens ?? s.currentRound.estimatedTokens;
      const duration = durationMs ?? null;
      const finalSpeed =
        duration && duration > 0 && tokenCount > 0
          ? Math.round((tokenCount / duration) * 1000)
          : null;

      const newCumulative: CumulativeStats = {
        totalRounds: s.cumulative.totalRounds + 1,
        totalPromptTokens: s.cumulative.totalPromptTokens + (promptTokens ?? 0),
        totalCompletionTokens:
          s.cumulative.totalCompletionTokens + (completionTokens ?? s.currentRound.estimatedTokens),
        totalTokens: s.cumulative.totalTokens + (usage?.total_tokens ?? tokenCount),
        totalDurationMs: s.cumulative.totalDurationMs + (duration ?? 0),
        totalToolCalls: s.cumulative.totalToolCalls,
      };

      const newRecord: RoundRecord = {
        index: newCumulative.totalRounds,
        completionTokens,
        estimatedTokens: s.currentRound.estimatedTokens,
        durationMs: duration,
        speed: finalSpeed,
        toolsCount: s.currentRound.toolsCount,
      };

      return {
        lastUsage: usage ?? s.lastUsage,
        currentRound: {
          ...s.currentRound,
          completionTokens,
          promptTokens,
          durationMs: duration,
          finalSpeed,
        },
        cumulative: newCumulative,
        roundsHistory: [...s.roundsHistory, newRecord],
      };
    });
  },

  handleError: (error) => {
    _clearPendingDelta();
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
      _clearPendingDelta();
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
        currentRound: { ...initialCurrentRound },
        cumulative: { ...initialCumulative },
        roundsHistory: [],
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
      const [newMessages, pending] = await Promise.all([
        SessionSMAPI.getMessages(key),
        SessionSMAPI.getPending(key),
      ]);
      const oldMessages = get().messages;
      // 增量合并：若最后一条 seq 和长度均相同，说明无新消息，跳过 messages 更新避免 UI 闪烁
      const oldLastSeq = oldMessages.length > 0 ? oldMessages[oldMessages.length - 1].seq : 0;
      const newLastSeq = newMessages.length > 0 ? newMessages[newMessages.length - 1].seq : 0;
      if (oldLastSeq === newLastSeq && oldMessages.length === newMessages.length) {
        set({ pendingCount: pending.length });
      } else {
        set({ messages: newMessages, pendingCount: pending.length });
      }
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
    if (!key || (!content.trim() && (!images || images.length === 0))) return;
    // 前置检查：SSE 未连接时不发送，避免消息发出但收不到事件
    if (get().sseState !== 'connected') {
      set({ lastError: 'SSE 未连接，请稍候' });
      return;
    }

    const atts = images && images.length > 0 ? images : null;
    const normalizedContent = content.trim() || '请帮我从这组照片中完成专业选片。';
    // 立即追加用户消息到 UI
    const userMessage: Message = {
      seq: get().messages.length > 0 ? get().messages[get().messages.length - 1].seq + 1 : 1,
      role: 'user',
      content: normalizedContent,
      tool_calls: null,
      tool_call_id: null,
      is_compaction: false,
      attachments: atts,
    };
    set((s) => ({ messages: [...s.messages, userMessage] }));

    // 发送到后端
    try {
      const result = await ChatAPI.send(key, normalizedContent, 'send', images);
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

  reset: () => {
    _clearPendingDelta();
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
      currentRound: { ...initialCurrentRound },
      cumulative: { ...initialCumulative },
      roundsHistory: [],
      pendingCount: 0,
      reconnectCounter: 0,
    });
  },
}));
