// Session 列表 Hook

import { useEffect } from 'react';
import { useSessionStore } from '../stores/sessionStore';

export function useSessionList(accountId?: number) {
  const { sessions, loading, error, fetchSessions } = useSessionStore();

  useEffect(() => {
    fetchSessions(accountId);
  }, [fetchSessions, accountId]);

  return { sessions, loading, error, refresh: () => fetchSessions(accountId) };
}
