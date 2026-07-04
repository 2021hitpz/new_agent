// SessionStatusBar —— 顶部状态栏

import { Space, Tag, Tooltip, Button } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import StatusBadge from '../../components/StatusBadge';
import { useChatStore } from '../../stores/chatStore';
import type { SessionStatus, SseState, TokenUsage } from '../../types/common';

interface SessionStatusBarProps {
  sessionKey: string | null;
  status: SessionStatus;
  sseState: SseState;
  lastUsage: TokenUsage | null;
  pendingCount: number;
  lastError: string | null;
}

export default function SessionStatusBar({
  sessionKey,
  status,
  sseState,
  lastUsage,
  pendingCount,
  lastError,
}: SessionStatusBarProps) {
  const triggerReconnect = useChatStore((s) => s.triggerReconnect);

  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '8px 16px',
        background: 'var(--ant-color-bg-container, #fff)',
        borderBottom: '1px solid var(--ant-color-border, #f0f0f0)',
        minHeight: 48,
      }}
    >
      <Space>
        {sessionKey ? (
          <code style={{ fontSize: 13 }}>{sessionKey}</code>
        ) : (
          <span style={{ color: '#999' }}>未选择会话</span>
        )}
        <StatusBadge status={status} type="session" />
      </Space>

      <Space size="middle">
        {pendingCount > 0 && (
          <Tag color="orange">pending: {pendingCount}</Tag>
        )}
        {lastError && (
          <Tooltip title={lastError}>
            <Tag color="error">错误</Tag>
          </Tooltip>
        )}
        {lastUsage && (
          <Tooltip title={`prompt: ${lastUsage.prompt_tokens} / completion: ${lastUsage.completion_tokens}`}>
            <Tag color="blue">{lastUsage.total_tokens} tokens</Tag>
          </Tooltip>
        )}
        <StatusBadge status={sseState} type="sse" size="small" />
        {sseState === 'disconnected' && sessionKey && (
          <Tooltip title="手动重连 SSE">
            <Button
              size="small"
              type="primary"
              ghost
              icon={<ReloadOutlined />}
              onClick={triggerReconnect}
            >
              重连
            </Button>
          </Tooltip>
        )}
      </Space>
    </div>
  );
}
