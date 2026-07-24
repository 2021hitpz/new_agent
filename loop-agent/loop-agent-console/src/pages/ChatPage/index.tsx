// ChatPage —— 聊天页（核心）
// 左侧 SessionList + 中间 MessageStream + 底部 MessageInput
// 右侧 Tab：统计 / 审美画像

import { useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Splitter, Tabs } from 'antd';
import { useChatStore } from '../../stores/chatStore';
import { useLlmStore } from '../../stores/llmStore';
import { useSessionStore } from '../../stores/sessionStore';
import { useSessionEvents } from '../../hooks/useSessionEvents';
import SessionList from './SessionList';
import MessageStream from './MessageStream';
import MessageInput from './MessageInput';
import StatsPanel from './StatsPanel';
import AestheticProfilePanel from './AestheticProfilePanel';

export default function ChatPage() {
  const { sessionKey: routeSessionKey } = useParams<{ sessionKey: string }>();
  const navigate = useNavigate();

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
  const currentSessionAM = useSessionStore((s) => s.currentSessionAM);
  const llmConfig = useLlmStore((s) => s.config);
  const fetchLlmConfig = useLlmStore((s) => s.fetchConfig);

  useEffect(() => {
    if (routeSessionKey && routeSessionKey !== sessionKey) {
      setSession(routeSessionKey);
      loadMessages();
      fetchSessionDetail(routeSessionKey);
    }
  }, [routeSessionKey, sessionKey, setSession, loadMessages, fetchSessionDetail]);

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

  const accountId = currentSessionAM?.account_id ?? null;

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
                compareDisabled={inputDisabled}
                onCompare={([a, b]) => {
                  sendMessage(
                    `[pair_compare] 我更想比较 ${a} 与 ${b}。请帮我对比这两张照片的优劣，并在我选定后记录反馈。`,
                    []
                  );
                }}
              />
            </div>
            <MessageInput
              onSend={(content, images) => sendMessage(content, images)}
              disabled={inputDisabled}
            />
          </div>
        </Splitter.Panel>
        <Splitter.Panel defaultSize={300} min={220} max={420}>
          <Tabs
            size="small"
            style={{ height: '100%', padding: '0 4px' }}
            items={[
              {
                key: 'stats',
                label: '统计',
                children: (
                  <StatsPanel
                    currentRound={currentRound}
                    cumulative={cumulative}
                    roundsHistory={roundsHistory}
                  />
                ),
              },
              {
                key: 'aesthetic',
                label: '审美画像',
                children: <AestheticProfilePanel accountId={accountId} />,
              },
            ]}
          />
        </Splitter.Panel>
      </Splitter>
    </div>
  );
}
