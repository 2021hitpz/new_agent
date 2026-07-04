// Skill Manager API（38086）
// 覆盖: Skill list/get/install/upload + tools/manifest

import { skillClient } from './client';
import type { ToolManifest } from '../types/tool';

export interface SkillSummary {
  name: string;
  description: string;
  path: string;
  content_preview: string;
}

export interface SkillDetail {
  name: string;
  description: string;
  content: string;
}

export interface InstallSkillReq {
  session_key: string;
  skill_name: string;
}

export interface InstallSkillResp {
  ok: boolean;
  installed_path?: string;
  worker_url?: string;
  error?: string;
}

export interface UploadSkillResp {
  ok: boolean;
  name: string;
  description: string;
  path: string;
  error?: string;
}

export const SkillAPI = {
  list: () =>
    skillClient
      .get<{ skills: SkillSummary[] }>('/skills')
      .then((r) => r.data.skills),

  get: (name: string) =>
    skillClient.get<SkillDetail>(`/skills/${name}`).then((r) => r.data),

  install: (data: InstallSkillReq) =>
    skillClient.post<InstallSkillResp>('/skills/install', data).then((r) => r.data),

  upload: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return skillClient
      .post<UploadSkillResp>('/skills/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data);
  },

  getManifest: () =>
    skillClient.get<ToolManifest>('/tools/manifest').then((r) => r.data),
};
