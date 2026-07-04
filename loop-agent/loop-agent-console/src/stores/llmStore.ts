// LLM 配置 Store

import { create } from 'zustand';
import { LlmAPI } from '../api/llm';
import type { LlmConfig, LlmProviderConfig, LlmTestResult } from '../types/llm';

interface LlmState {
  config: LlmConfig | null;
  loading: boolean;
  error: string | null;

  // 测试状态
  testResult: LlmTestResult | null;
  testingProvider: string | null;

  fetchConfig: () => Promise<void>;
  saveConfig: (config: LlmConfig) => Promise<void>;
  setDefault: (providerName: string) => Promise<void>;
  addProvider: (name: string, provider: LlmProviderConfig) => Promise<void>;
  updateProvider: (name: string, provider: LlmProviderConfig) => Promise<void>;
  deleteProvider: (name: string) => Promise<void>;
  testProvider: (name: string) => Promise<void>;
  testCustom: (config: LlmProviderConfig) => Promise<void>;
  reset: () => void;
}

export const useLlmStore = create<LlmState>((set, get) => ({
  config: null,
  loading: false,
  error: null,
  testResult: null,
  testingProvider: null,

  fetchConfig: async () => {
    set({ loading: true, error: null });
    try {
      const config = await LlmAPI.getConfig();
      set({ config, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  saveConfig: async (config) => {
    set({ loading: true, error: null });
    try {
      await LlmAPI.putConfig(config);
      set({ config, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  setDefault: async (providerName) => {
    const config = get().config;
    if (!config) return;
    const newConfig = { ...config, default: providerName };
    await get().saveConfig(newConfig);
  },

  addProvider: async (name, provider) => {
    const config = get().config;
    if (!config) return;
    const newConfig = {
      ...config,
      providers: { ...config.providers, [name]: provider },
    };
    await get().saveConfig(newConfig);
  },

  updateProvider: async (name, provider) => {
    const config = get().config;
    if (!config) return;
    const newConfig = {
      ...config,
      providers: { ...config.providers, [name]: provider },
    };
    await get().saveConfig(newConfig);
  },

  deleteProvider: async (name) => {
    const config = get().config;
    if (!config) return;
    const newProviders = { ...config.providers };
    delete newProviders[name];
    const newDefault = config.default === name ? '' : config.default;
    const newConfig = { ...config, providers: newProviders, default: newDefault };
    await get().saveConfig(newConfig);
  },

  testProvider: async (name) => {
    set({ testingProvider: name, testResult: null, error: null });
    try {
      const result = await LlmAPI.test({ provider_name: name });
      set({ testResult: result, testingProvider: null });
    } catch (e) {
      set({ error: (e as Error).message, testingProvider: null });
    }
  },

  testCustom: async (providerConfig) => {
    set({ testingProvider: '__custom__', testResult: null, error: null });
    try {
      const result = await LlmAPI.test({ config: providerConfig });
      set({ testResult: result, testingProvider: null });
    } catch (e) {
      set({ error: (e as Error).message, testingProvider: null });
    }
  },

  reset: () => set({ config: null, loading: false, error: null, testResult: null, testingProvider: null }),
}));
