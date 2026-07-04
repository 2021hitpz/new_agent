// Tool / ToolServer 相关类型（与 OpenAPI 对齐）

export interface ToolServer {
  id: number;
  name: string;
  url: string;
}

export interface RegisterToolServerReq {
  url: string;
  name?: string;
}

export interface ToolConflict {
  tool_name: string;
  old_server: string;
  new_server: string;
}

export interface RegisterToolServerResp {
  ok: boolean;
  name: string;
  url: string;
  registered_tools: string[];
  registered_groups: string[];
  conflicts: ToolConflict[];
}

export interface ToolRegistryEntry {
  tool_name: string;
  server_url: string;
  description: string | null;
  tool_type: 'tool' | 'group';
  group_key: string | null;
  parameters: Record<string, unknown>;
  required_env: string[];
  optional_env: string[];
}

export interface ManifestTool {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  timeout_seconds: number;
  required_env: string[];
  optional_env: string[];
  tool_type: 'tool' | 'group';
  group_key: string | null;
}

export interface ToolGroup {
  name: string;
  children: string[];
}

export interface ToolManifest {
  server_name: string;
  tools: ManifestTool[];
  groups: ToolGroup[];
}
