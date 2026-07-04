// axios 请求封装

import type { AxiosInstance } from 'axios';
import { message } from 'antd';

/** 为 axios 实例设置统一错误拦截器 */
export function setupInterceptor(client: AxiosInstance): AxiosInstance {
  client.interceptors.response.use(
    (res) => res,
    (err) => {
      const detail = err.response?.data?.detail || err.message || '请求失败';
      // 401/403 不弹 message（由全局处理）
      if (err.response?.status !== 401 && err.response?.status !== 403) {
        message.error(detail);
      }
      return Promise.reject(new Error(detail));
    }
  );
  return client;
}

/** 提取错误信息 */
export function extractError(err: unknown): string {
  if (err instanceof Error) return err.message;
  if (typeof err === 'string') return err;
  return '未知错误';
}
