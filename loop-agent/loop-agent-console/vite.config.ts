import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

// 7 个后端服务 proxy 配置
// 开发环境下通过前缀映射避免 CORS，rewrite 去掉前缀
const proxyTargets = {
  '/api-am': 28080,     // Account Manager
  '/api-sm': 28081,     // Session Manager
  '/api-worker': 28082, // Worker
  '/api-skill': 38086,  // Skill Manager
  '/api-cts': 38083,    // Core Tool Server
  '/api-mts': 38084,    // Misc Tool Server
  '/api-qw': 38085,     // Integration Backend
};

const proxy = Object.fromEntries(
  Object.entries(proxyTargets).map(([prefix, port]) => [
    prefix,
    {
      target: `http://127.0.0.1:${port}`,
      changeOrigin: true,
      rewrite: (p: string) => p.replace(new RegExp(`^${prefix}`), ''),
      // 禁用 socket 超时，防止 SSE 长连接被 proxy 断开
      timeout: 0,
    },
  ])
);

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  server: {
    port: 5173,
    proxy,
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'react-vendor': ['react', 'react-dom', 'react-router-dom'],
          'antd-vendor': ['antd'],
          'markdown-vendor': ['react-markdown', 'remark-gfm', 'react-syntax-highlighter'],
        },
      },
    },
    chunkSizeWarningLimit: 800,
  },
});
