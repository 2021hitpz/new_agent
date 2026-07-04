// Account 相关类型（与 OpenAPI Account schemas 对齐）

export interface CreateAccountReq {
  name: string;
  default_worker_url?: string;
  default_model?: string;
  extra_config?: Record<string, unknown>;
  env_vars?: Record<string, string>;
}

export interface AccountSummary {
  id: number;
  name: string;
  default_worker_url: string | null;
  default_model: string | null;
}

export interface AccountDetail extends AccountSummary {
  env_vars: Record<string, string>;
  extra_config: Record<string, unknown> | null;
}

export interface UpdateAccountConfigReq {
  default_worker_url?: string;
  default_model?: string;
  extra_config?: Record<string, unknown>;
  env_vars?: Record<string, string>;
}

export interface AccountEnvVars {
  account_id: number;
  env_vars: Record<string, string>;
}
