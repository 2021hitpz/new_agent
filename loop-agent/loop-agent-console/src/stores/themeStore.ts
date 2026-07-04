// Theme Store —— 暗色/亮色主题切换

import { create } from 'zustand';

type ThemeMode = 'light' | 'dark';

interface ThemeState {
  mode: ThemeMode;
  toggle: () => void;
  setMode: (mode: ThemeMode) => void;
}

// 从 localStorage 读取偏好
function getInitialMode(): ThemeMode {
  if (typeof window === 'undefined') return 'light';
  const saved = localStorage.getItem('theme-mode');
  if (saved === 'dark' || saved === 'light') return saved;
  // 跟随系统偏好
  if (window.matchMedia('(prefers-color-scheme: dark)').matches) return 'dark';
  return 'light';
}

export const useThemeStore = create<ThemeState>((set, get) => ({
  mode: getInitialMode(),
  toggle: () => {
    const newMode = get().mode === 'light' ? 'dark' : 'light';
    localStorage.setItem('theme-mode', newMode);
    set({ mode: newMode });
  },
  setMode: (mode) => {
    localStorage.setItem('theme-mode', mode);
    set({ mode });
  },
}));
