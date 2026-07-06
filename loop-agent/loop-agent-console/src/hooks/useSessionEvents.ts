// useSessionEvents —— SSE Hook
// 管理 EventSource 生命周期，将 SSE 事件分发到 chatStore
// 支持无限重连（指数退避封顶 30s），断线重连按 last_id 续读

import { useEffect, useRef } from 'react';
import { useChatStore } from '../stores/chatStore';
import { parseSseData, buildSseUrl } from '../utils/sse';
import { RECONNECT_DELAYS } from '../utils/constants';
import type { SseEvent } from '../types/sse';

export function useSessionEvents(sessionKey: string | undefined) {
  const eventSourceRef = useRef<EventSource | null>(null);
  const reconnectAttemptRef = useRef(0);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // 记录最后收到的 SSE 事件 id（Redis Stream msg_id），重连时拼到 URL 续读
  const lastEventIdRef = useRef<string>('');

  const {
    setSession,
    setSseState,
    alignAfterConnect,
    handleHello,
    handleRoundStart,
    handleTextDelta,
    handleThinkingDelta,
    handleAssistantMessage,
    handleRoundDone,
    handleError,
    handleCompaction,
    reconnectCounter,
  } = useChatStore();

  useEffect(() => {
    if (!sessionKey) return;

    // isActive 标记：防止 effect 清理后（如 StrictMode 双执行）过期的 onopen 回调触发 alignAfterConnect
    let isActive = true;

    // 设置当前 session
    setSession(sessionKey);
    // 切换 session 时重置续读断点
    lastEventIdRef.current = '';

    const connect = () => {
      setSseState('connecting');
      // 重连时把 last_id 拼到 query param，后端从 Redis Stream 续读补回错过事件
      const url = buildSseUrl(sessionKey, lastEventIdRef.current);
      const es = new EventSource(url);
      eventSourceRef.current = es;

      // 连接建立：对齐 sseState + session status + 消息（首次与重连都触发）
      es.onopen = () => {
        if (!isActive) return; // effect 已被清理，跳过
        reconnectAttemptRef.current = 0;
        setSseState('connected');
        alignAfterConnect();
      };

      // hello 是命名事件（仅首次连接发），用 addEventListener
      es.addEventListener('hello', (e: MessageEvent) => {
        if (!isActive) return;
        const event = parseSseData(e.data);
        if (event?.type === 'hello') {
          handleHello(event.session_key);
        }
      });

      // 其余 7 种事件是默认 message 事件，均带 id: <stream_id>
      es.onmessage = (e: MessageEvent) => {
        if (!isActive) return;
        // 记录 stream id，供下次重连续读（hello 无 id 不记录）
        if (e.lastEventId) {
          lastEventIdRef.current = e.lastEventId;
        }
        const event = parseSseData(e.data);
        if (!event) return;
        dispatchEvent(event);
      };

      es.onerror = () => {
        es.close();
        eventSourceRef.current = null;
        if (!isActive) return; // effect 已被清理，不再重连
        setSseState('disconnected');

        // 无限重连 + 指数退避封顶 30s（RECONNECT_DELAYS 末尾值）
        const idx = Math.min(
          reconnectAttemptRef.current,
          RECONNECT_DELAYS.length - 1
        );
        const delay = RECONNECT_DELAYS[idx];
        reconnectAttemptRef.current++;
        reconnectTimerRef.current = setTimeout(() => {
          connect();
        }, delay);
      };
    };

    // 事件分发函数
    const dispatchEvent = (event: SseEvent) => {
      switch (event.type) {
        case 'round_start':
          handleRoundStart(event.run_id, event.tools, event.started_at);
          break;
        case 'text_delta':
          handleTextDelta(event.content);
          break;
        case 'thinking_delta':
          handleThinkingDelta(event.content);
          break;
        case 'assistant_message':
          handleAssistantMessage(event.content, event.tool_calls, event.run_id);
          break;
        case 'round_done':
          handleRoundDone(event.usage, event.duration_ms);
          break;
        case 'error':
          handleError(event.error);
          break;
        case 'compaction':
          handleCompaction(event.summary, event.tokens_before);
          break;
        // hello 已由 addEventListener 处理，不会走到这里
      }
    };

    connect();

    // 清理函数
    return () => {
      isActive = false;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      reconnectAttemptRef.current = 0;
      lastEventIdRef.current = '';
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionKey, reconnectCounter]);
}
