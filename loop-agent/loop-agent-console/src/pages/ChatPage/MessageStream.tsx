// MessageStream —— 消息流（核心区域）
// 包含: 状态栏 + 思考过程 + 消息列表 + 流式输出

import { useEffect, useRef } from 'react';
import { Empty, Spin } from 'antd';
import { RobotOutlined } from '@ant-design/icons';
import SessionStatusBar from './SessionStatusBar';
import ThinkingPanel from './ThinkingPanel';
import MessageItem from './MessageItem';
import MarkdownRenderer from '../../components/MarkdownRenderer';
import type { Message } from '../../types/session';
import type { ImageAttachment } from '../../types/session';
import type { SessionStatus, SseState, TokenUsage } from '../../types/common';
import type { CurrentRoundStats, CumulativeStats } from '../../stores/chatStore';

interface MessageStreamProps {
  sessionKey: string | null;
  messages: Message[];
  streamingText: string;
  streamingThinking: string;
  sessionStatus: SessionStatus;
  sseState: SseState;
  lastUsage: TokenUsage | null;
  pendingCount: number;
  lastError: string | null;
  currentRound: CurrentRoundStats;
  cumulative: CumulativeStats;
  onCompare?: (ids: [string, string]) => void;
  compareDisabled?: boolean;
}

export default function MessageStream({
  sessionKey,
  messages,
  streamingText,
  streamingThinking,
  sessionStatus,
  sseState,
  lastUsage,
  pendingCount,
  lastError,
  currentRound,
  cumulative,
  onCompare,
  compareDisabled,
}: MessageStreamProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // 自动滚动到底部
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, streamingText, streamingThinking]);

  // 构建 tool_call_id → result 的映射
  const toolResults = new Map<string, { content: string; isError: boolean; attachments?: ImageAttachment[] }>();
  for (const msg of messages) {
    if (msg.role === 'tool' && msg.tool_call_id) {
      const content = msg.content || '';
      const isError = content.toLowerCase().includes('"is_error":true') ||
                      content.toLowerCase().startsWith('error');
      toolResults.set(msg.tool_call_id, {
        content,
        isError,
        attachments: msg.attachments ?? undefined,
      });
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <SessionStatusBar
        sessionKey={sessionKey}
        status={sessionStatus}
        sseState={sseState}
        lastUsage={lastUsage}
        pendingCount={pendingCount}
        lastError={lastError}
        currentRound={currentRound}
        cumulative={cumulative}
      />

      <div style={{ flex: 1, overflow: 'auto', padding: '16px 24px' }}>
        {!sessionKey ? (
          <Empty description="请从左侧选择一个会话" style={{ marginTop: 80 }} />
        ) : messages.length === 0 && !streamingText ? (
          <Empty description="暂无消息，发送消息开始对话" style={{ marginTop: 80 }} />
        ) : (
          <>
            {messages.map((msg) => (
              <MessageItem
                key={msg.seq}
                message={msg}
                toolResults={toolResults}
                onCompare={onCompare}
                compareDisabled={compareDisabled}
              />
            ))}

            {/* 流式思考过程 */}
            {streamingThinking && (
              <ThinkingPanel content={streamingThinking} defaultExpanded />
            )}

            {/* 流式输出中的临时消息 */}
            {streamingText && (
              <div style={{ display: 'flex', margin: '12px 0' }}>
                <div style={{ marginRight: 8, marginTop: 4 }}>
                  <RobotOutlined style={{ color: 'var(--signal)', fontSize: 18 }} />
                </div>
                <div style={{ maxWidth: '80%' }}>
                  <MarkdownRenderer content={streamingText} />
                  {sessionStatus === 'running' && (
                    <span
                      style={{
                        display: 'inline-block',
                        width: 8,
                        height: 16,
                        background: 'var(--signal)',
                        marginLeft: 2,
                        animation: 'blink 1s infinite',
                        verticalAlign: 'text-bottom',
                      }}
                    />
                  )}
                </div>
              </div>
            )}

            {/* 等待工具结果时的提示 */}
            {sessionStatus === 'waiting' && !streamingText && (
              <div style={{ textAlign: 'center', padding: 16, color: 'var(--text-muted)' }}>
                <Spin size="small" />
                <span style={{ marginLeft: 8 }}>等待工具执行结果...</span>
              </div>
            )}
          </>
        )}
        <div ref={bottomRef} />
      </div>

      <style>{`
        @keyframes blink {
          0%, 50% { opacity: 1; }
          51%, 100% { opacity: 0; }
        }
      `}</style>
    </div>
  );
}
