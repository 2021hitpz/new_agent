// Session Manager API（SM, 28081）
// 覆盖: Chat (send/tool-result/notify) + messages + pending

import { smClient } from './client';
import type {
  ToolResultReq,
  SessionDetailSM,
  Message,
  PendingMessage,
  ImageAttachment,
} from '../types/session';
import type { SendResponse, NotifyResponse, OkResponse } from '../types/common';

// ==================== Chat ====================

export const ChatAPI = {
  send: (
    key: string,
    content: string,
    source = 'send',
    images?: ImageAttachment[]
  ) =>
    smClient
      .post<SendResponse>(`/sessions/${key}/send`, {
        content,
        source,
        images: images ?? [],
      })
      .then((r) => r.data),

  toolResult: (key: string, data: ToolResultReq) =>
    smClient.post<OkResponse>(`/sessions/${key}/tool-result`, data).then((r) => r.data),

  notify: (key: string, content: string, source = 'notify') =>
    smClient
      .post<NotifyResponse>(`/sessions/${key}/notify`, { content, source })
      .then((r) => r.data),
};

// ==================== Session 查询 (SM 端) ====================

export const SessionSMAPI = {
  get: (key: string) =>
    smClient.get<SessionDetailSM>(`/sessions/${key}`).then((r) => r.data),

  getMessages: (key: string, limit = 100) =>
    smClient
      .get<{ messages: Message[] }>(`/sessions/${key}/messages`, {
        params: { limit },
      })
      .then((r) => r.data.messages),

  getPending: (key: string) =>
    smClient
      .get<{ pending: PendingMessage[] }>(`/sessions/${key}/pending`)
      .then((r) => r.data.pending),

  resetCircuit: (key: string) =>
    smClient.post<OkResponse>(`/sessions/${key}/reset-circuit`).then((r) => r.data),
};

// ==================== Health ====================

export const SMHealthAPI = {
  check: () => smClient.get<{ status: string; service: string }>('/health').then((r) => r.data),
};
