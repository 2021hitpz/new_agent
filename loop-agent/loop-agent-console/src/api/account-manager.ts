// Account Manager API（AM, 28080）
// 覆盖: Account/Session CRUD + ToolServer/Worker 注册 + SSE + Config

import { amClient } from './client';
import type {
  AccountSummary,
  AccountDetail,
  AccountEnvVars,
  CreateAccountReq,
  UpdateAccountConfigReq,
} from '../types/account';
import type {
  CreateSessionReq,
  SessionSummary,
  SessionListItem,
  SessionDetailAM,
  UpdateSessionConfigReq,
  ForkResponse,
} from '../types/session';
import type {
  ToolServer,
  RegisterToolServerReq,
  RegisterToolServerResp,
  ToolRegistryEntry,
} from '../types/tool';
import type { Worker, RegisterWorkerReq } from '../types/worker';
import type { OkResponse, OkWithSessionsResponse } from '../types/common';

// ==================== Account ====================

export const AccountAPI = {
  create: (data: CreateAccountReq) =>
    amClient.post<AccountSummary>('/accounts', data).then((r) => r.data),

  list: () =>
    amClient.get<{ accounts: AccountSummary[] }>('/accounts').then((r) => r.data.accounts),

  get: (id: number) =>
    amClient.get<AccountDetail>(`/accounts/${id}`).then((r) => r.data),

  updateConfig: (id: number, data: UpdateAccountConfigReq, cascade = false) =>
    amClient
      .patch<OkWithSessionsResponse>(`/accounts/${id}/config`, data, {
        params: { cascade },
      })
      .then((r) => r.data),

  getEnvVars: (id: number) =>
    amClient.get<AccountEnvVars>(`/accounts/${id}/env-vars`).then((r) => r.data),

  setEnvVar: (id: number, name: string, value: string) =>
    amClient
      .put<OkResponse>(`/accounts/${id}/env-vars`, null, {
        params: { name, value },
      })
      .then((r) => r.data),
};

// ==================== Session (AM 端) ====================

export const SessionAMAPI = {
  create: (data: CreateSessionReq) =>
    amClient.post<SessionSummary>('/sessions', data).then((r) => r.data),

  list: (accountId?: number) =>
    amClient
      .get<{ sessions: SessionListItem[] }>('/sessions', {
        params: accountId ? { account_id: accountId } : undefined,
      })
      .then((r) => r.data.sessions),

  get: (key: string) =>
    amClient.get<SessionDetailAM>(`/sessions/${key}`).then((r) => r.data),

  updateConfig: (key: string, data: UpdateSessionConfigReq) =>
    amClient.patch<OkResponse>(`/sessions/${key}/config`, data).then((r) => r.data),

  fork: (key: string) =>
    amClient.post<ForkResponse>(`/sessions/${key}/fork`).then((r) => r.data),

  delete: (key: string) =>
    amClient.delete<OkResponse>(`/sessions/${key}`).then((r) => r.data),
};

// ==================== Tool Server ====================

export const ToolServerAPI = {
  register: (data: RegisterToolServerReq) =>
    amClient.post<RegisterToolServerResp>('/tool-servers/register', data).then((r) => r.data),

  list: () =>
    amClient.get<{ tool_servers: ToolServer[] }>('/tool-servers').then((r) => r.data.tool_servers),

  listRegistry: () =>
    amClient.get<{ tools: ToolRegistryEntry[] }>('/tool-registry').then((r) => r.data.tools),
};

// ==================== Worker 管理 ====================

export const WorkerMgmtAPI = {
  register: (data: RegisterWorkerReq) =>
    amClient.post<Worker>('/worker/register', data).then((r) => r.data),

  list: () =>
    amClient.get<{ workers: Worker[] }>('/workers').then((r) => r.data.workers),
};

// ==================== Config ====================

export const ConfigAPI = {
  sync: () =>
    amClient
      .post<{
        ok: boolean;
        sessions_updated: number;
        default_tools: string[];
        system_prompt_blocks: number;
      }>('/config/sync')
      .then((r) => r.data),

  get: () =>
    amClient.get<Record<string, unknown>>('/config').then((r) => r.data),
};

// ==================== Health ====================

export const HealthAPI = {
  am: () => amClient.get<{ status: string; service: string }>('/health').then((r) => r.data),
};
