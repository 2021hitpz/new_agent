// ChatPage —— 聊天页（核心）
// 左侧 SessionList + 中间 MessageStream + 底部 MessageInput

import { useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Splitter } from 'antd';
import { useChatStore } from '../../stores/chatStore';
import { useLlmStore } from '../../stores/llmStore';
import { useSessionStore } from '../../stores/sessionStore';
import { useSessionEvents } from '../../hooks/useSessionEvents';
import SessionList from './SessionList';
import MessageStream from './MessageStream';
import MessageInput from './MessageInput';
import StatsPanel from './StatsPanel';

export default function ChatPage() {
  const { sessionKey: routeSessionKey } = useParams<{ sessionKey: string }>();
  const navigate = useNavigate();

  // SSE Hook 自动管理连接生命周期
  useSessionEvents(routeSessionKey);

  const {
    sessionKey,
    messages,
    streamingText,
    streamingThinking,
    sessionStatus,
    sseState,
    lastUsage,
    lastError,
    pendingCount,
    currentRound,
    cumulative,
    roundsHistory,
    sendMessage,
    loadMessages,
    setSession,
  } = useChatStore();

  const fetchSessionDetail = useSessionStore((s) => s.fetchSessionDetail);
  const llmConfig = useLlmStore((s) => s.config);
  const fetchLlmConfig = useLlmStore((s) => s.fetchConfig);

  // 当路由参数变化时，同步到 store + 拉取 session 详情（供模型选择器读取）
  useEffect(() => {
    if (routeSessionKey && routeSessionKey !== sessionKey) {
      setSession(routeSessionKey);
      loadMessages();
      fetchSessionDetail(routeSessionKey);
    }
  }, [routeSessionKey, sessionKey, setSession, loadMessages, fetchSessionDetail]);

  // 拉取 LLM 配置（模型选择器数据源），仅拉一次
  useEffect(() => {
    if (!llmConfig) {
      fetchLlmConfig();
    }
  }, [llmConfig, fetchLlmConfig]);

  const handleSelectSession = (key: string) => {
    navigate(`/chat/${key}`);
  };

  const inputDisabled =
    !sessionKey ||
    sessionStatus === 'running' ||
    sessionStatus === 'waiting' ||
    sseState !== 'connected';

  return (
    <div style={{ height: 'calc(100vh - 112px)', background: 'var(--surface)', borderRadius: 8, overflow: 'hidden' }}>
      <Splitter style={{ height: '100%' }}>
        <Splitter.Panel defaultSize={280} min={200} max={400}>
          <SessionList currentKey={sessionKey} onSelect={handleSelectSession} />
        </Splitter.Panel>
        <Splitter.Panel>
          <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
            <div style={{ flex: 1, minHeight: 0 }}>
              <MessageStream
                sessionKey={sessionKey}
                messages={messages}
                streamingText={streamingText}
                streamingThinking={streamingThinking}
                sessionStatus={sessionStatus}
                sseState={sseState}
                lastUsage={lastUsage}
                pendingCount={pendingCount}
                lastError={lastError}
                currentRound={currentRound}
                cumulative={cumulative}
              />
            </div>
            <MessageInput
              onSend={(content, images) => sendMessage(content, images)}
              disabled={inputDisabled}
            />
          </div>
        </Splitter.Panel>
        <Splitter.Panel defaultSize={280} min={200} max={400}>
          <StatsPanel
            currentRound={currentRound}
            cumulative={cumulative}
            roundsHistory={roundsHistory}
          />
        </Splitter.Panel>
      </Splitter>
    </div>
  );
}
