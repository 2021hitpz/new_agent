// Config Store

import { create } from 'zustand';
import { ConfigAPI } from '../api/account-manager';

interface ConfigState {
  config: Record<string, unknown> | null;
  syncResult: {
    ok: boolean;
    sessions_updated: number;
    default_tools: string[];
    system_prompt_blocks: number;
  } | null;
  loading: boolean;
  error: string | null;

  fetchConfig: () => Promise<void>;
  syncConfig: () => Promise<void>;
  reset: () => void;
}

export const useConfigStore = create<ConfigState>((set) => ({
  config: null,
  syncResult: null,
  loading: false,
  error: null,

  fetchConfig: async () => {
    set({ loading: true, error: null });
    try {
      const config = await ConfigAPI.get();
      set({ config, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  syncConfig: async () => {
    set({ loading: true, error: null });
    try {
      const syncResult = await ConfigAPI.sync();
      set({ syncResult, loading: false });
      // 同步后刷新配置
      const config = await ConfigAPI.get();
      set({ config });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  reset: () => set({ config: null, syncResult: null, loading: false, error: null }),
}));
