// MessageItem —— 单条消息渲染
// 根据 role 渲染不同样式: user/assistant/tool/compaction

import { UserOutlined, RobotOutlined } from '@ant-design/icons';
import MarkdownRenderer from '../../components/MarkdownRenderer';
import ToolCallCard from './ToolCallCard';
import type { Message, ToolCall, ImageAttachment } from '../../types/session';

interface MessageItemProps {
  message: Message;
  // 关联的 tool 消息结果（tool_call_id 匹配）
  toolResults?: Map<string, { content: string; isError: boolean; attachments?: ImageAttachment[] }>;
}

export default function MessageItem({ message, toolResults }: MessageItemProps) {
  // 压缩标记 banner
  if (message.role === 'compaction' || message.is_compaction) {
    return (
      <div
        style={{
          margin: '8px 0',
          padding: '8px 16px',
          background: '#fffbe6',
          border: '1px solid #ffe58f',
          borderRadius: 6,
          textAlign: 'center',
          fontSize: 13,
          color: '#d48806',
        }}
      >
        {message.content || '历史已压缩'}
      </div>
    );
  }

  // 用户消息 —— 蓝色气泡，右对齐
  if (message.role === 'user') {
    return (
      <div style={{ display: 'flex', justifyContent: 'flex-end', margin: '12px 0' }}>
        <div
          style={{
            maxWidth: '70%',
            padding: '8px 14px',
            background: '#1677ff',
            color: '#fff',
            borderRadius: '12px 12px 2px 12px',
            fontSize: 14,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
          }}
        >
          {message.content}
          {message.attachments && message.attachments.length > 0 && (
            <div style={{ marginTop: 4, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {message.attachments.map((a, i) => (
                <img
                  key={i}
                  src={a.data}
                  alt="附件"
                  style={{ maxWidth: 200, maxHeight: 200, borderRadius: 8, display: 'block' }}
                />
              ))}
            </div>
          )}
        </div>
        <div style={{ marginLeft: 8, marginTop: 4 }}>
          <UserOutlined style={{ color: '#1677ff', fontSize: 18 }} />
        </div>
      </div>
    );
  }

  // 工具结果消息 —— 灰色卡片
  if (message.role === 'tool') {
    const toolCallId = message.tool_call_id;
    const result = message.content || '';
    const isError = result.toLowerCase().startsWith('error') || result.toLowerCase().includes('"is_error":true');
    return (
      <div style={{ margin: '4px 0 4px 24px' }}>
        <ToolCallCard
          toolCall={
            {
              id: toolCallId || '',
              type: 'function',
              function: { name: `tool_result`, arguments: '{}' },
            } as ToolCall
          }
          result={result}
          isError={isError}
        />
      </div>
    );
  }

  // assistant 消息 —— Markdown 渲染，左对齐
  const attachedImages: ImageAttachment[] = message.tool_calls
    ? message.tool_calls.flatMap((tc) => toolResults?.get(tc.id)?.attachments ?? [])
    : [];
  return (
    <div style={{ display: 'flex', margin: '12px 0' }}>
      <div style={{ marginRight: 8, marginTop: 4 }}>
        <RobotOutlined style={{ color: '#52c41a', fontSize: 18 }} />
      </div>
      <div style={{ maxWidth: '80%', minWidth: 0 }}>
        {message.content && <MarkdownRenderer content={message.content} />}
        {attachedImages.length > 0 && (
          <div style={{ marginTop: 4, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {attachedImages.map((a, i) => (
              <img
                key={i}
                src={a.data}
                alt="生成图片"
                style={{ maxWidth: 320, maxHeight: 320, borderRadius: 8 }}
              />
            ))}
          </div>
        )}
        {message.tool_calls && message.tool_calls.length > 0 && (
          <div style={{ marginTop: 8 }}>
            {message.tool_calls.map((tc) => {
              const result = toolResults?.get(tc.id);
              return (
                <ToolCallCard
                  key={tc.id}
                  toolCall={tc}
                  result={result?.content}
                  isError={result?.isError}
                  loading={!result}
                />
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
