// StatsPanel —— 右侧统计面板
// 展示当前轮详情 + 累计统计 + 轮次历史

import { Card, Statistic, Tag, Empty, Divider } from 'antd';
import {
  ClockCircleOutlined,
  ThunderboltOutlined,
  CodeOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import type { CurrentRoundStats, CumulativeStats, RoundRecord } from '../../stores/chatStore';

interface StatsPanelProps {
  currentRound: CurrentRoundStats;
  cumulative: CumulativeStats;
  roundsHistory: RoundRecord[];
}

export default function StatsPanel({ currentRound, cumulative, roundsHistory }: StatsPanelProps) {
  const isRunning = currentRound.durationMs === null && currentRound.runId !== null;
  const isDone = currentRound.durationMs !== null;
  const displayTokens = currentRound.completionTokens ?? currentRound.estimatedTokens;
  const displaySpeed = currentRound.finalSpeed ?? currentRound.currentSpeed;
  const avgSpeed =
    cumulative.totalDurationMs > 0
      ? Math.round((cumulative.totalCompletionTokens / cumulative.totalDurationMs) * 1000)
      : 0;

  return (
    <div
      className="stats-panel-bg"
      style={{
        height: '100%',
        overflow: 'auto',
        padding: '12px',
      }}
    >
      {/* 当前轮 */}
      <Card size="small" title="当前轮" style={{ marginBottom: 12 }}>
        {!isRunning && !isDone ? (
          <Empty description="暂无运行中的轮次" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px 12px' }}>
            <Statistic
              title="状态"
              valueRender={() => (
                <Tag color={isRunning ? 'processing' : 'success'}>
                  {isRunning ? '运行中' : '已完成'}
                </Tag>
              )}
            />
            <Statistic
              title="耗时"
              value={currentRound.durationMs !== null
                ? `${(currentRound.durationMs / 1000).toFixed(1)}s`
                : '—'}
              prefix={<ClockCircleOutlined />}
            />
            <Statistic
              title="速度"
              value={displaySpeed > 0 ? `${displaySpeed} tok/s` : '—'}
              prefix={<ThunderboltOutlined />}
            />
            <Statistic
              title="Token"
              value={displayTokens > 0 ? displayTokens : '—'}
              suffix={currentRound.completionTokens === null && displayTokens > 0 ? '(估)' : ''}
            />
            <Statistic
              title="Prompt"
              value={currentRound.promptTokens ?? '—'}
            />
            <Statistic
              title="工具调用"
              value={currentRound.toolsCount}
              prefix={<CodeOutlined />}
            />
          </div>
        )}
      </Card>

      {/* 累计统计 */}
      <Card size="small" title="累计统计" style={{ marginBottom: 12 }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px 12px' }}>
          <Statistic title="总轮次" value={cumulative.totalRounds} />
          <Statistic title="总 Token" value={cumulative.totalTokens} />
          <Statistic title="Prompt" value={cumulative.totalPromptTokens} />
          <Statistic title="Completion" value={cumulative.totalCompletionTokens} />
          <Statistic
            title="总耗时"
            value={`${(cumulative.totalDurationMs / 1000).toFixed(1)}s`}
            prefix={<ClockCircleOutlined />}
          />
          <Statistic
            title="总工具"
            value={cumulative.totalToolCalls}
            prefix={<CodeOutlined />}
          />
        </div>
        {avgSpeed > 0 && (
          <>
            <Divider style={{ margin: '8px 0' }} />
            <Statistic
              title="平均速度"
              value={`${avgSpeed} tok/s`}
              prefix={<ThunderboltOutlined />}
            />
          </>
        )}
      </Card>

      {/* 轮次历史 */}
      <Card
        size="small"
        title={
          <span>
            <ReloadOutlined style={{ marginRight: 4 }} />
            轮次历史
          </span>
        }
      >
        {roundsHistory.length === 0 ? (
          <Empty description="暂无历史" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {roundsHistory
              .slice()
              .reverse()
              .map((r) => (
                <div
                  key={r.index}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                    padding: '4px 8px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: 4,
                    fontSize: 12,
                  }}
                >
                  <Tag style={{ minWidth: 28, textAlign: 'center' }}>#{r.index}</Tag>
                  <span style={{ flex: 1 }}>
                    {r.completionTokens ?? r.estimatedTokens}
                    {r.completionTokens === null ? ' tok(估)' : ' tok'}
                  </span>
                  <span style={{ color: 'var(--text-muted)' }}>
                    {r.durationMs !== null ? `${(r.durationMs / 1000).toFixed(1)}s` : '—'}
                  </span>
                  <span style={{ color: 'var(--text-muted)' }}>
                    {r.speed !== null ? `${r.speed} t/s` : ''}
                  </span>
                  {r.toolsCount > 0 && (
                    <Tag color="geekblue" style={{ margin: 0 }}>
                      {r.toolsCount}工具
                    </Tag>
                  )}
                </div>
              ))}
          </div>
        )}
      </Card>
    </div>
  );
}
