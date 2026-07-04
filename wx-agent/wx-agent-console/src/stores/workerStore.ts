// Worker Store —— Worker 列表 + 文件浏览

import { create } from 'zustand';
import { WorkerMgmtAPI } from '../api/account-manager';
import { WorkerFsAPI, WorkerProcessAPI } from '../api/worker';
import type { Worker, RegisterWorkerReq, DirEntry, FileReadResult, ProcessHandle } from '../types/worker';

interface WorkerState {
  workers: Worker[];
  loading: boolean;
  error: string | null;

  // 文件浏览
  currentPath: string;
  dirEntries: DirEntry[];
  fileContent: FileReadResult | null;
  fileLoading: boolean;

  // 进程列表
  processes: ProcessHandle[];

  fetchWorkers: () => Promise<void>;
  registerWorker: (data: RegisterWorkerReq) => Promise<void>;
  browseDir: (workerUrl: string, path: string) => Promise<void>;
  readFile: (workerUrl: string, path: string) => Promise<void>;
  fetchProcesses: (workerUrl: string) => Promise<void>;
  setCurrentPath: (path: string) => void;
  reset: () => void;
}

export const useWorkerStore = create<WorkerState>((set) => ({
  workers: [],
  loading: false,
  error: null,
  currentPath: '.',
  dirEntries: [],
  fileContent: null,
  fileLoading: false,
  processes: [],

  fetchWorkers: async () => {
    set({ loading: true, error: null });
    try {
      const workers = await WorkerMgmtAPI.list();
      set({ workers, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  registerWorker: async (data) => {
    await WorkerMgmtAPI.register(data);
    // 重新获取列表
    try {
      const workers = await WorkerMgmtAPI.list();
      set({ workers });
    } catch {
      // 忽略
    }
  },

  browseDir: async (workerUrl, path) => {
    set({ fileLoading: true, error: null });
    try {
      const result = await WorkerFsAPI.list(workerUrl, path);
      set({ dirEntries: result.entries, currentPath: result.path, fileContent: null, fileLoading: false });
    } catch (e) {
      set({ error: (e as Error).message, fileLoading: false });
    }
  },

  readFile: async (workerUrl, path) => {
    set({ fileLoading: true, error: null });
    try {
      const fileContent = await WorkerFsAPI.read(workerUrl, path);
      set({ fileContent, fileLoading: false });
    } catch (e) {
      set({ error: (e as Error).message, fileLoading: false });
    }
  },

  fetchProcesses: async (workerUrl) => {
    try {
      const processes = await WorkerProcessAPI.list(workerUrl);
      set({ processes });
    } catch (e) {
      set({ error: (e as Error).message });
    }
  },

  setCurrentPath: (path) => set({ currentPath: path }),

  reset: () =>
    set({ workers: [], loading: false, error: null, currentPath: '.', dirEntries: [], fileContent: null, fileLoading: false, processes: [] }),
}));
