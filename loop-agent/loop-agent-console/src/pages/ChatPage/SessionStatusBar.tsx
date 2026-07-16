// SessionStatusBar —— 顶部状态栏
// 包含签名元素：Agent Loop 状态机轨道指示器

import { useState, useEffect } from 'react';
import { Space, Tag, Tooltip, Button, Select } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import StatusBadge from '../../components/StatusBadge';
import { useChatStore } from '../../stores/chatStore';
import { useLlmStore } from '../../stores/llmStore';
import { useSessionStore } from '../../stores/sessionStore';
import { SessionSMAPI } from '../../api/session-manager';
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

/* ============================================================
 * 签名元素：Agent Loop 状态机轨道指示器
 * 把 idle → running → waiting → running → idle 回环可视化
 * 三节点水平轨道，当前节点高亮发光
 * ============================================================ */
function LoopIndicator({ status }: { status: SessionStatus }) {
  const nodes: { key: SessionStatus; label: string }[] = [
    { key: 'idle', label: 'idle' },
    { key: 'running', label: 'running' },
    { key: 'waiting', label: 'waiting' },
  ];

  // 当前激活节点索引
  const activeIndex = nodes.findIndex((n) => n.key === status);

  return (
    <div className="loop-indicator" aria-label={`Agent Loop 状态: ${status}`}>
      {nodes.map((node, i) => {
        const isActive = i === activeIndex;
        const isPassed = activeIndex > i;
        const isWaitingActive = isActive && status === 'waiting';
        const isRunningActive = isActive && status === 'running';

        return (
          <div key={node.key} style={{ display: 'flex', alignItems: 'center' }}>
            <div
              className={`loop-indicator__node ${
                isWaitingActive ? 'loop-indicator__node--waiting' : ''
              } ${isActive && !isWaitingActive ? 'loop-indicator__node--active' : ''}`}
            >
              <div
                className={[
                  'loop-indicator__dot',
                  isActive && isWaitingActive ? 'loop-indicator__dot--waiting' : '',
                  isActive && !isWaitingActive ? 'loop-indicator__dot--active' : '',
                  isRunningActive ? 'loop-indicator__dot--running' : '',
                ]
                  .filter(Boolean)
                  .join(' ')}
              />
              <span className="loop-indicator__label">{node.label}</span>
            </div>
            {i < nodes.length - 1 && (
              <div
                className={`loop-indicator__line ${isPassed ? 'loop-indicator__line--passed' : ''}`}
              />
            )}
          </div>
        );
      })}
    </div>
  );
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
  const llmConfig = useLlmStore((s) => s.config);
  const currentSessionAM = useSessionStore((s) => s.currentSessionAM);
  const updateSessionConfig = useSessionStore((s) => s.updateSessionConfig);
  const [now, setNow] = useState(Date.now());
  const [switching, setSwitching] = useState(false);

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

  // 模型选择器数据源
  const providerNames = llmConfig ? Object.keys(llmConfig.providers) : [];
  const currentProvider =
    (currentSessionAM?.model_config?.provider_name as string | undefined) ??
    llmConfig?.default ??
    '';

  const handleSwitchModel = async (name: string) => {
    if (!sessionKey) return;
    setSwitching(true);
    try {
      await updateSessionConfig(sessionKey, {
        model_settings: { provider_name: name },
      });
      await SessionSMAPI.resetCircuit(sessionKey);
    } catch {
      // 切换失败：忽略，用户可重试
    } finally {
      setSwitching(false);
    }
  };

  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '8px 16px',
        background: 'var(--surface)',
        borderBottom: '1px solid var(--border)',
        minHeight: 48,
        gap: 16,
        flexWrap: 'wrap',
      }}
    >
      <Space>
        {sessionKey ? (
          <code style={{ fontSize: 13, fontFamily: 'var(--font-mono)' }}>{sessionKey}</code>
        ) : (
          <span className="text-muted">未选择会话</span>
        )}
        {sessionKey && providerNames.length > 0 && (
          <Select
            size="small"
            style={{ minWidth: 160 }}
            value={currentProvider || undefined}
            loading={switching}
            disabled={switching}
            onChange={handleSwitchModel}
            options={providerNames.map((name) => ({
              label: name === llmConfig?.default ? `${name} (默认)` : name,
              value: name,
            }))}
          />
        )}
        {/* 签名元素：Agent Loop 状态机轨道指示器 */}
        <LoopIndicator status={status} />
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

        {/* 当前轮指标 —— signal 色 */}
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
