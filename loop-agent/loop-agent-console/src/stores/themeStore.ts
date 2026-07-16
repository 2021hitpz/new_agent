// Theme Store —— 暗色/亮色主题切换

import { create } from 'zustand';

type ThemeMode = 'light' | 'dark';

interface ThemeState {
  mode: ThemeMode;
  toggle: () => void;
  setMode: (mode: ThemeMode) => void;
}

// 同步 data-theme 到 <html>，驱动 CSS 变量切换
function syncDataTheme(mode: ThemeMode) {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = mode;
  }
}

// 从 localStorage 读取偏好
function getInitialMode(): ThemeMode {
  if (typeof window === 'undefined') return 'dark';
  const saved = localStorage.getItem('theme-mode');
  if (saved === 'dark' || saved === 'light') return saved;
  // 跟随系统偏好
  if (window.matchMedia('(prefers-color-scheme: dark)').matches) return 'dark';
  return 'dark';
}

const initialMode = getInitialMode();
syncDataTheme(initialMode);

export const useThemeStore = create<ThemeState>((set, get) => ({
  mode: initialMode,
  toggle: () => {
    const newMode = get().mode === 'light' ? 'dark' : 'light';
    localStorage.setItem('theme-mode', newMode);
    syncDataTheme(newMode);
    set({ mode: newMode });
  },
  setMode: (mode) => {
    localStorage.setItem('theme-mode', mode);
    syncDataTheme(mode);
    set({ mode });
  },
}));
