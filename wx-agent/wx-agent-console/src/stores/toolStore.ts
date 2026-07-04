// Tool Store —— 工具注册表 + 工具服务器

import { create } from 'zustand';
import { ToolServerAPI } from '../api/account-manager';
import type { ToolServer, RegisterToolServerReq, RegisterToolServerResp, ToolRegistryEntry } from '../types/tool';

interface ToolState {
  toolServers: ToolServer[];
  toolRegistry: ToolRegistryEntry[];
  loading: boolean;
  error: string | null;
  lastRegisterResult: RegisterToolServerResp | null;

  fetchToolServers: () => Promise<void>;
  fetchToolRegistry: () => Promise<void>;
  registerToolServer: (data: RegisterToolServerReq) => Promise<void>;
  reset: () => void;
}

export const useToolStore = create<ToolState>((set, get) => ({
  toolServers: [],
  toolRegistry: [],
  loading: false,
  error: null,
  lastRegisterResult: null,

  fetchToolServers: async () => {
    set({ loading: true, error: null });
    try {
      const toolServers = await ToolServerAPI.list();
      set({ toolServers, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  fetchToolRegistry: async () => {
    set({ loading: true, error: null });
    try {
      const toolRegistry = await ToolServerAPI.listRegistry();
      set({ toolRegistry, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  registerToolServer: async (data) => {
    set({ loading: true, error: null });
    try {
      const result = await ToolServerAPI.register(data);
      set({ lastRegisterResult: result, loading: false });
      await get().fetchToolServers();
      await get().fetchToolRegistry();
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  reset: () => set({ toolServers: [], toolRegistry: [], loading: false, error: null, lastRegisterResult: null }),
}));
