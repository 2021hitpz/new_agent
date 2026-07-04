// Skill Store

import { create } from 'zustand';
import { SkillAPI } from '../api/skill-manager';
import type { SkillSummary } from '../api/skill-manager';

interface SkillState {
  skills: SkillSummary[];
  currentContent: { name: string; description: string; content: string } | null;
  loading: boolean;
  error: string | null;

  fetchSkills: () => Promise<void>;
  fetchSkill: (name: string) => Promise<void>;
  installSkill: (sessionKey: string, skillName: string) => Promise<{ ok: boolean; error?: string }>;
  uploadSkill: (file: File) => Promise<{ ok: boolean; name?: string; error?: string }>;
  reset: () => void;
}

export const useSkillStore = create<SkillState>((set, get) => ({
  skills: [],
  currentContent: null,
  loading: false,
  error: null,

  fetchSkills: async () => {
    set({ loading: true, error: null });
    try {
      const skills = await SkillAPI.list();
      set({ skills, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  fetchSkill: async (name) => {
    set({ loading: true, error: null });
    try {
      const currentContent = await SkillAPI.get(name);
      set({ currentContent, loading: false });
    } catch (e) {
      set({ error: (e as Error).message, loading: false });
    }
  },

  installSkill: async (sessionKey, skillName) => {
    try {
      const result = await SkillAPI.install({ session_key: sessionKey, skill_name: skillName });
      return { ok: result.ok, error: result.error };
    } catch (e) {
      return { ok: false, error: (e as Error).message };
    }
  },

  uploadSkill: async (file) => {
    try {
      const result = await SkillAPI.upload(file);
      await get().fetchSkills();
      return { ok: true, name: result.name };
    } catch (e) {
      return { ok: false, error: (e as Error).message };
    }
  },

  reset: () => set({ skills: [], currentContent: null, loading: false, error: null }),
}));
