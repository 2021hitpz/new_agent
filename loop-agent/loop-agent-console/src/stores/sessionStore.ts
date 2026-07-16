// Session Store（管理 Session 列表和详情）

import { create } from 'zustand';
import { SessionAMAPI } from '../api/account-manager';
import { SessionSMAPI } from '../api/session-manager';
import type {
  SessionListItem,
  SessionDetailAM,
  SessionDetailSM,
  CreateSessionReq,
} from '../types/session';

interface SessionState {
  sessions: SessionListItem[];
  currentSessionAM: SessionDetailAM | null;
  currentSessionSM: SessionDetailSM | null;
  loading: boolean;
  error: string | null;

  fetchSessions: (accountId?: number) => Promise<void>;
  fetchSessionDetail: (key: string) => Promise<void>;
  fetchSessionSM: (key: string) => Promise<void>;
  createSession: (data: CreateSessionReq) => Promise<string>;
  forkSession: (key: string) => Promise<string>;
  deleteSession: (key: string) => Promise<void>;
  updateSessionConfig: (
    key: string,
    data: Parameters<typeof SessionAMAPI.updateConfig>[1]
  ) => Promise<void>;
  renameSession: (key: string, name: string) => Promise<void>;
  reset: () => void;
}

export const useSessionStore = create<SessionState>((set, get) => ({
  sessions: [],
  currentSessionAM: null,
  currentSessionSM: null,
  loading: false,
  error: null,

  fetchSessions: async (accountId) => {
    set({ loading: true, error: null });
    try {
      const sessions = await SessionAMAPI.list(accountId);
      set({ sessions, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  fetchSessionDetail: async (key) => {
    set({ loading: true, error: null });
    try {
      const currentSessionAM = await SessionAMAPI.get(key);
      set({ currentSessionAM, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  fetchSessionSM: async (key) => {
    try {
      const currentSessionSM = await SessionSMAPI.get(key);
      set({ currentSessionSM });
    } catch (e) {
      set({ error: (e as Error).message });
    }
  },

  createSession: async (data) => {
    const result = await SessionAMAPI.create(data);
    await get().fetchSessions();
    return result.key;
  },

  forkSession: async (key) => {
    const result = await SessionAMAPI.fork(key);
    await get().fetchSessions();
    return result.key;
  },

  deleteSession: async (key) => {
    await SessionAMAPI.delete(key);
    await get().fetchSessions();
  },

  updateSessionConfig: async (key, data) => {
    await SessionAMAPI.updateConfig(key, data);
    await get().fetchSessionDetail(key);
  },

  renameSession: async (key, name) => {
    await SessionAMAPI.updateConfig(key, { name });
    set((s) => ({
      sessions: s.sessions.map((sess) =>
        sess.key === key ? { ...sess, name } : sess
      ),
    }));
  },

  reset: () =>
    set({ sessions: [], currentSessionAM: null, currentSessionSM: null, loading: false, error: null }),
}));
