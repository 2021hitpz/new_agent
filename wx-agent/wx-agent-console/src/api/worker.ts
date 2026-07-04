// Worker API（28082）
// 覆盖: /fs/* + /process/* + /api/env + /workspace
// 注意: Worker API 无 /api/v1 前缀

import { createWorkerClient } from './client';
import type {
  FileStat,
  FileReadResult,
  DirEntry,
  ExecResult,
  ProcessHandle,
  ProcessOutput,
  WorkspaceInfo,
} from '../types/worker';
import type { OkResponse } from '../types/common';

// ==================== 文件系统 ====================

export const WorkerFsAPI = {
  stat: (workerUrl: string, path: string) =>
    createWorkerClient(workerUrl)
      .get<FileStat>('/fs/stat', { params: { path } })
      .then((r) => r.data),

  read: (workerUrl: string, path: string, offset = 0, limit = 2000) =>
    createWorkerClient(workerUrl)
      .post<FileReadResult>('/fs/read', { path, offset, limit })
      .then((r) => r.data),

  write: (workerUrl: string, path: string, content: string) =>
    createWorkerClient(workerUrl)
      .post<{ path: string; bytes: number }>('/fs/write', { path, content })
      .then((r) => r.data),

  list: (workerUrl: string, path = '.') =>
    createWorkerClient(workerUrl)
      .get<{ path: string; entries: DirEntry[] }>('/fs/list', { params: { path } })
      .then((r) => r.data),

  delete: (workerUrl: string, path: string) =>
    createWorkerClient(workerUrl)
      .post<{ path: string; deleted: boolean }>('/fs/delete', { path })
      .then((r) => r.data),
};

// ==================== 进程管理 ====================

export const WorkerProcessAPI = {
  exec: (
    workerUrl: string,
    command: string,
    opts?: { cwd?: string; env?: Record<string, string>; timeout?: number }
  ) =>
    createWorkerClient(workerUrl)
      .post<ExecResult>('/process/exec', { command, ...opts })
      .then((r) => r.data),

  start: (
    workerUrl: string,
    command: string,
    opts?: { cwd?: string; env?: Record<string, string> }
  ) =>
    createWorkerClient(workerUrl)
      .post<ProcessHandle>('/process/start', { command, ...opts })
      .then((r) => r.data),

  list: (workerUrl: string) =>
    createWorkerClient(workerUrl)
      .get<{ processes: ProcessHandle[] }>('/process/list')
      .then((r) => r.data.processes),

  get: (workerUrl: string, pid: string) =>
    createWorkerClient(workerUrl)
      .get<ProcessHandle>(`/process/${pid}`)
      .then((r) => r.data),

  getOutput: (
    workerUrl: string,
    pid: string,
    opts?: { source?: string; tail?: number; filter?: string }
  ) =>
    createWorkerClient(workerUrl)
      .get<ProcessOutput>(`/process/${pid}/output`, { params: opts })
      .then((r) => r.data),

  kill: (workerUrl: string, pid: string, force = false) =>
    createWorkerClient(workerUrl)
      .post<{ pid: string; killed: boolean; signal?: string; exit_code?: number }>(
        `/process/${pid}/kill`,
        { force }
      )
      .then((r) => r.data),

  writeStdin: (workerUrl: string, pid: string, data: string) =>
    createWorkerClient(workerUrl)
      .post<{ pid: string; written: boolean; bytes: number }>(
        `/process/${pid}/stdin`,
        { data }
      )
      .then((r) => r.data),
};

// ==================== 环境变量 ====================

export const WorkerEnvAPI = {
  get: (workerUrl: string) =>
    createWorkerClient(workerUrl)
      .get<{ env: Record<string, string> }>('/api/env')
      .then((r) => r.data.env),

  set: (workerUrl: string, env: Record<string, string>) =>
    createWorkerClient(workerUrl)
      .put<OkResponse & { current_keys: string[] }>('/api/env', { env })
      .then((r) => r.data),
};

// ==================== 工作区 ====================

export const WorkerMiscAPI = {
  workspace: (workerUrl: string) =>
    createWorkerClient(workerUrl)
      .get<WorkspaceInfo>('/workspace')
      .then((r) => r.data),

  health: (workerUrl: string) =>
    createWorkerClient(workerUrl)
      .get<{ status: string; workspace: string; processes: number }>('/health')
      .then((r) => r.data),
};
