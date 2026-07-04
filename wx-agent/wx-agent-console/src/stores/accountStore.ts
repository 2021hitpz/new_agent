// Account Store

import { create } from 'zustand';
import { AccountAPI } from '../api/account-manager';
import type { AccountSummary, AccountDetail } from '../types/account';

interface AccountState {
  accounts: AccountSummary[];
  currentAccount: AccountDetail | null;
  loading: boolean;
  error: string | null;

  fetchAccounts: () => Promise<void>;
  fetchAccount: (id: number) => Promise<void>;
  createAccount: (data: Parameters<typeof AccountAPI.create>[0]) => Promise<void>;
  updateAccountConfig: (
    id: number,
    data: Parameters<typeof AccountAPI.updateConfig>[1],
    cascade?: boolean
  ) => Promise<void>;
  setEnvVar: (id: number, name: string, value: string) => Promise<void>;
  reset: () => void;
}

export const useAccountStore = create<AccountState>((set, get) => ({
  accounts: [],
  currentAccount: null,
  loading: false,
  error: null,

  fetchAccounts: async () => {
    set({ loading: true, error: null });
    try {
      const accounts = await AccountAPI.list();
      set({ accounts, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  fetchAccount: async (id) => {
    set({ loading: true, error: null });
    try {
      const currentAccount = await AccountAPI.get(id);
      set({ currentAccount, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  createAccount: async (data) => {
    await AccountAPI.create(data);
    await get().fetchAccounts();
  },

  updateAccountConfig: async (id, data, cascade) => {
    await AccountAPI.updateConfig(id, data, cascade);
    await get().fetchAccount(id);
  },

  setEnvVar: async (id, name, value) => {
    await AccountAPI.setEnvVar(id, name, value);
    await get().fetchAccount(id);
  },

  reset: () => set({ accounts: [], currentAccount: null, loading: false, error: null }),
}));
