// SessionList —— 左侧 session 列表

import { useEffect } from 'react';
import { List, Button, Input, Empty, Spin } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { useState } from 'react';
import StatusBadge from '../../components/StatusBadge';
import { useSessionStore } from '../../stores/sessionStore';
import type { SessionListItem } from '../../types/session';

interface SessionListProps {
  currentKey: string | null;
  onSelect: (key: string) => void;
}

export default function SessionList({ currentKey, onSelect }: SessionListProps) {
  const { sessions, loading, fetchSessions } = useSessionStore();
  const [search, setSearch] = useState('');

  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  const filtered = sessions.filter((s) =>
    s.key.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div style={{ padding: '8px 12px', display: 'flex', gap: 8 }}>
        <Input.Search
          placeholder="搜索 session..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          size="small"
          allowClear
        />
        <Button
          size="small"
          icon={<ReloadOutlined />}
          onClick={() => fetchSessions()}
        />
      </div>
      <div style={{ flex: 1, overflow: 'auto' }}>
        {loading && sessions.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 24 }}>
            <Spin />
          </div>
        ) : filtered.length === 0 ? (
          <Empty description="暂无会话" style={{ marginTop: 48 }} />
        ) : (
          <List
            dataSource={filtered}
            renderItem={(item: SessionListItem) => (
              <List.Item
                onClick={() => onSelect(item.key)}
                style={{
                  cursor: 'pointer',
                  padding: '8px 12px',
                  background: currentKey === item.key ? '#e6f4ff' : undefined,
                  borderLeft:
                    currentKey === item.key ? '3px solid #1677ff' : '3px solid transparent',
                  transition: 'all 0.2s',
                }}
              >
                <div style={{ width: '100%', minWidth: 0 }}>
                  <div
                    style={{
                      fontSize: 12,
                      fontFamily: 'monospace',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      color: '#333',
                    }}
                  >
                    {item.key}
                  </div>
                  <div style={{ marginTop: 2 }}>
                    <StatusBadge status={item.status} size="small" />
                    <span style={{ marginLeft: 8, fontSize: 11, color: '#999' }}>
                      #{item.account_id}
                    </span>
                  </div>
                </div>
              </List.Item>
            )}
          />
        )}
      </div>
    </div>
  );
}
