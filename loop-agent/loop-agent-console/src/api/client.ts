// axios 实例创建

import axios from 'axios';
import { setupInterceptor } from '../utils/request';

// Account Manager client（开发环境通过 /api-am proxy）
export const amClient = setupInterceptor(
  axios.create({ baseURL: '/api-am/api/v1' })
);

// Session Manager client
export const smClient = setupInterceptor(
  axios.create({ baseURL: '/api-sm/api/v1' })
);

// Skill Manager client
export const skillClient = setupInterceptor(
  axios.create({ baseURL: '/api-skill/api/v1' })
);

/**
 * Worker client 是动态的 —— 每个 session 可能使用不同的 worker_url。
 * 开发环境：如果 worker_url 指向 127.0.0.1/localhost，通过 /api-worker proxy。
 * 生产环境：直接使用 worker_url。
 */
export function createWorkerClient(workerUrl: string) {
  const isLocal =
    workerUrl.includes('127.0.0.1') || workerUrl.includes('localhost');
  const baseURL = isLocal ? '/api-worker' : workerUrl;
  return setupInterceptor(axios.create({ baseURL }));
}
