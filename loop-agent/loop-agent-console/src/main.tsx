import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { ConfigProvider, theme } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import App from './App';
import { useThemeStore } from './stores/themeStore';
import './styles/theme.css';

// 从 CSS 变量值注入 antd token，让所有 antd 组件自动继承设计系统
function buildToken(mode: 'light' | 'dark') {
  const isDark = mode === 'dark';
  return {
    colorPrimary: isDark ? '#34D399' : '#0E9F7E',
    colorBgContainer: isDark ? '#111821' : '#FFFFFF',
    colorBgElevated: isDark ? '#1B2430' : '#FFFFFF',
    colorBgLayout: isDark ? '#0B0F14' : '#F6F7F9',
    colorBorder: isDark ? '#232C38' : '#E4E9EF',
    colorBorderSecondary: isDark ? '#1B2430' : '#EDF1F6',
    colorText: isDark ? '#D5DDE6' : '#1A2332',
    colorTextSecondary: isDark ? '#7A8694' : '#5B6878',
    colorTextTertiary: isDark ? '#5C6878' : '#8A95A4',
    colorLink: isDark ? '#4FA8E0' : '#0B6BCB',
    colorSuccess: isDark ? '#34D399' : '#0E9F7E',
    colorWarning: isDark ? '#E0A82E' : '#B8750A',
    colorError: isDark ? '#F26565' : '#D64545',
    fontFamily:
      "'IBM Plex Sans', 'PingFang SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    fontFamilyCode: "'IBM Plex Mono', 'SF Mono', Consolas, monospace",
    borderRadius: 8,
    wireframe: false,
  };
}

function ThemedApp() {
  const mode = useThemeStore((s) => s.mode);

  // 同步 data-theme 到 <html>，驱动 CSS 变量切换
  React.useEffect(() => {
    document.documentElement.dataset.theme = mode;
  }, [mode]);

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: buildToken(mode),
        algorithm: mode === 'dark' ? theme.darkAlgorithm : theme.defaultAlgorithm,
        components: {
          Layout: {
            headerBg: mode === 'dark' ? '#111821' : '#FFFFFF',
            bodyBg: mode === 'dark' ? '#0B0F14' : '#F6F7F9',
            siderBg: '#0B0F14',
          },
          Menu: {
            darkItemBg: '#0B0F14',
            darkSubMenuItemBg: '#111821',
            darkItemSelectedBg: 'rgba(52, 211, 153, 0.14)',
            darkItemSelectedColor: '#34D399',
            darkItemHoverBg: '#1B2430',
            darkItemColor: '#7A8694',
          },
          Card: {
            colorBgContainer: mode === 'dark' ? '#111821' : '#FFFFFF',
          },
        },
      }}
    >
      <App />
    </ConfigProvider>
  );
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <ThemedApp />
    </BrowserRouter>
  </React.StrictMode>
);
