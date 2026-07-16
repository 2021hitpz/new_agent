// SessionList —— 左侧 session 列表

import { useEffect, useState } from 'react';
import { List, Button, Input, Empty, Spin, Popover } from 'antd';
import { ReloadOutlined, EditOutlined } from '@ant-design/icons';
import StatusBadge from '../../components/StatusBadge';
import { useSessionStore } from '../../stores/sessionStore';
import type { SessionListItem } from '../../types/session';

interface SessionListProps {
  currentKey: string | null;
  onSelect: (key: string) => void;
}

export default function SessionList({ currentKey, onSelect }: SessionListProps) {
  const { sessions, loading, fetchSessions, renameSession } = useSessionStore();
  const [search, setSearch] = useState('');
  const [editName, setEditName] = useState('');

  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  const filtered = sessions.filter(
    (s) =>
      s.key.toLowerCase().includes(search.toLowerCase()) ||
      (s.name || '').toLowerCase().includes(search.toLowerCase())
  );

  const handleRename = async (key: string) => {
    await renameSession(key, editName);
  };

  const renderRenamePopover = (item: SessionListItem) => (
    <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
      <Input
        size="small"
        value={editName}
        onChange={(e) => setEditName(e.target.value)}
        placeholder="会话名称"
        style={{ width: 160 }}
        onPressEnter={() => handleRename(item.key)}
      />
      <Button size="small" type="primary" onClick={() => handleRename(item.key)}>
        保存
      </Button>
    </div>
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
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                    <div
                      style={{
                        flex: 1,
                        fontSize: 12,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        color: '#333',
                        fontWeight: item.name ? 500 : 400,
                      }}
                    >
                      {item.name || item.key}
                    </div>
                    <Popover
                      trigger="click"
                      placement="right"
                      title="重命名会话"
                      content={renderRenamePopover(item)}
                      onOpenChange={(open) => {
                        if (open) setEditName(item.name || '');
                      }}
                    >
                      <Button
                        type="text"
                        size="small"
                        icon={<EditOutlined />}
                        onClick={(e) => e.stopPropagation()}
                        style={{ flexShrink: 0 }}
                      />
                    </Popover>
                  </div>
                  {!item.name && (
                    <div
                      style={{
                        fontSize: 10,
                        fontFamily: 'monospace',
                        color: '#aaa',
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {item.key}
                    </div>
                  )}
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
