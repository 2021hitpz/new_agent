// LLM 配置管理 API（SM, 28081）
// 覆盖: GET/PUT /llm/config + POST /llm/test

import { smClient } from './client';
import type { LlmConfig, LlmTestReq, LlmTestResult } from '../types/llm';
import type { OkResponse } from '../types/common';

export const LlmAPI = {
  getConfig: () =>
    smClient.get<LlmConfig>('/llm/config').then((r) => r.data),

  putConfig: (config: LlmConfig) =>
    smClient.put<OkResponse>('/llm/config', config).then((r) => r.data),

  test: (req: LlmTestReq) =>
    smClient.post<LlmTestResult>('/llm/test', req).then((r) => r.data),
};
