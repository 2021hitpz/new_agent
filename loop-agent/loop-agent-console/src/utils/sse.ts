// SSE 工具函数

import type { SseEvent } from '../types/sse';

/** 解析 SSE data 字段为事件对象 */
export function parseSseData(data: string): SseEvent | null {
  try {
    const parsed = JSON.parse(data);
    if (parsed && typeof parsed.type === 'string') {
      return parsed as SseEvent;
    }
  } catch {
    // 忽略解析失败
  }
  return null;
}

/** 构建 SSE URL（开发环境走 proxy）。
 *  断线重连时传入 lastId，拼成 ?last_id=<lastId> 让后端从 Stream 续读。
 *  手动 new EventSource 不自动带 Last-Event-ID header，必须用 query param。
 */
export function buildSseUrl(sessionKey: string, lastId?: string): string {
  const base = `/api-am/api/v1/sessions/${encodeURIComponent(sessionKey)}/events`;
  if (lastId && lastId !== '$') {
    return `${base}?last_id=${encodeURIComponent(lastId)}`;
  }
  return base;
}
