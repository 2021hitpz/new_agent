// LLM 配置类型定义

export type ProviderType = 'openai' | 'anthropic' | 'mock';

export interface LlmProviderConfig {
  provider: ProviderType;
  api_key?: string;
  base_url?: string;
  model?: string;
  temperature?: number;
  auth_header?: string;
  extra_headers?: Record<string, string>;
  scripts?: unknown[]; // mock 专用
}

export interface LlmConfig {
  default: string;
  providers: Record<string, LlmProviderConfig>;
}

export interface LlmTestReq {
  config?: LlmProviderConfig;
  provider_name?: string;
  message?: string;
}

export interface LlmTestResult {
  ok: boolean;
  response?: string;
  events?: number;
  usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
  error?: string;
}
