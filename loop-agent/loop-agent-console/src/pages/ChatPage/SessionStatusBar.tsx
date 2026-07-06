// SessionStatusBar —— 顶部状态栏

import { useState, useEffect } from 'react';
import { Space, Tag, Tooltip, Button } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import StatusBadge from '../../components/StatusBadge';
import { useChatStore } from '../../stores/chatStore';
import type { SessionStatus, SseState, TokenUsage } from '../../types/common';
import type { CurrentRoundStats, CumulativeStats } from '../../stores/chatStore';

interface SessionStatusBarProps {
  sessionKey: string | null;
  status: SessionStatus;
  sseState: SseState;
  lastUsage: TokenUsage | null;
  pendingCount: number;
  lastError: string | null;
  currentRound: CurrentRoundStats;
  cumulative: CumulativeStats;
}

export default function SessionStatusBar({
  sessionKey,
  status,
  sseState,
  pendingCount,
  lastError,
  currentRound,
  cumulative,
}: SessionStatusBarProps) {
  const triggerReconnect = useChatStore((s) => s.triggerReconnect);
  const [now, setNow] = useState(Date.now());

  // running 时每 500ms 刷新 now，确保耗时/速度持续更新
  useEffect(() => {
    if (status !== 'running') return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [status]);

  const isRunning = status === 'running';
  const isDone = currentRound.durationMs !== null;

  // 计算显示值
  const displayTokens = currentRound.completionTokens ?? currentRound.estimatedTokens;
  const displaySpeed = currentRound.finalSpeed ?? currentRound.currentSpeed;
  const displayDurationMs = currentRound.durationMs ?? (currentRound.startedAt ? now - currentRound.startedAt : 0);
  const durationSec = (displayDurationMs / 1000).toFixed(1);
  const isEstimated = currentRound.completionTokens === null;

  // 累计平均速度
  const avgSpeed =
    cumulative.totalDurationMs > 0
      ? Math.round((cumulative.totalCompletionTokens / cumulative.totalDurationMs) * 1000)
      : 0;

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

        {/* 当前轮指标 */}
        {(isRunning || isDone) && (
          <Space size={4}>
            <Tag color={isRunning ? 'processing' : 'blue'}>
              {displayTokens} tok{isEstimated ? ' (估)' : ''}
            </Tag>
            <Tag color={isRunning ? 'processing' : 'blue'}>
              {displaySpeed} tok/s
            </Tag>
            <Tag color={isRunning ? 'processing' : 'blue'}>
              {durationSec}s
            </Tag>
          </Space>
        )}

        {/* 累计统计 */}
        {cumulative.totalRounds > 0 && (
          <Tooltip
            title={
              <div>
                <div>prompt: {cumulative.totalPromptTokens}</div>
                <div>completion: {cumulative.totalCompletionTokens}</div>
                <div>总耗时: {(cumulative.totalDurationMs / 1000).toFixed(1)}s</div>
                <div>总工具调用: {cumulative.totalToolCalls}</div>
                <div>平均速度: {avgSpeed} tok/s</div>
              </div>
            }
          >
            <Tag color="purple">
              累计 {cumulative.totalRounds} 轮 · {cumulative.totalTokens} tok
            </Tag>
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
