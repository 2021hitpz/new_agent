// Worker 相关类型（与 OpenAPI 对齐）

import type { WorkerType } from './common';

export interface Worker {
  id: number;
  name: string;
  worker_url: string;
  type: WorkerType;
}

export interface RegisterWorkerReq {
  name: string;
  worker_url: string;
  type?: WorkerType;
}

export interface FileStat {
  path: string;
  is_dir: boolean;
  is_file: boolean;
  size: number;
  mode: string;
  mtime: number;
  ctime: number;
}

export interface FileReadResult {
  path: string;
  content: string;
  total_lines: number;
  offset: number;
  limit: number;
}

export interface DirEntry {
  name: string;
  path: string;
  is_dir: boolean;
  is_file: boolean;
  size: number;
  modified: number;
}

export interface ExecResult {
  command: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  duration_ms: number | null;
  timeout?: boolean;
}

export interface ProcessHandle {
  pid: string;
  os_pid: number;
  command: string;
  started_at: number;
  exit_code: number | null;
  finished: boolean;
  cwd: string;
}

export interface ProcessOutput {
  pid: string;
  source: string;
  lines: string[];
  total_lines_in_buf: number;
  finished: boolean;
  exit_code: number | null;
  error?: string;
}

export interface WorkspaceInfo {
  workspace: string;
  capabilities: string[];
}
