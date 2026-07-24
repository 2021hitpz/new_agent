// MessageItem —— 单条消息渲染
// 根据 role 渲染不同样式: user/assistant/tool/compaction
// 用户消息附件支持 A/B 对比多选

import { useState } from 'react';
import { Button, Checkbox, Space } from 'antd';
import { UserOutlined, RobotOutlined, SwapOutlined } from '@ant-design/icons';
import MarkdownRenderer from '../../components/MarkdownRenderer';
import ToolCallCard from './ToolCallCard';
import type { Message, ToolCall, ImageAttachment } from '../../types/session';

interface MessageItemProps {
  message: Message;
  toolResults?: Map<string, { content: string; isError: boolean; attachments?: ImageAttachment[] }>;
  onCompare?: (ids: [string, string]) => void;
  compareDisabled?: boolean;
}

function imageLabel(a: ImageAttachment, index: number): string {
  const stable = a.id || `img_?`;
  return `${stable} · image-${index + 1}${a.name ? ` · ${a.name}` : ''}`;
}

export default function MessageItem({
  message,
  toolResults,
  onCompare,
  compareDisabled,
}: MessageItemProps) {
  const [selected, setSelected] = useState<string[]>([]);

  if (message.role === 'compaction' || message.is_compaction) {
    return (
      <div
        className="banner-amber"
        style={{
          margin: '8px 0',
          padding: '8px 16px',
          textAlign: 'center',
          fontSize: 13,
        }}
      >
        {message.content || '历史已压缩'}
      </div>
    );
  }

  if (message.role === 'user') {
    const atts = message.attachments ?? [];
    const toggle = (id: string) => {
      setSelected((prev) => {
        if (prev.includes(id)) return prev.filter((x) => x !== id);
        if (prev.length >= 2) return [prev[1], id];
        return [...prev, id];
      });
    };

    return (
      <div style={{ display: 'flex', justifyContent: 'flex-end', margin: '12px 0' }}>
        <div
          className="msg-bubble--user"
          style={{
            maxWidth: '70%',
            padding: '8px 14px',
            fontSize: 14,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
          }}
        >
          {message.content}
          {atts.length > 0 && (
            <div style={{ marginTop: 4 }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                {atts.map((a, i) => {
                  const sid = a.id || `local-${i}`;
                  return (
                    <div key={sid} style={{ position: 'relative' }}>
                      <div style={{ marginBottom: 2, fontSize: 11, opacity: 0.75 }}>
                        {imageLabel(a, i)}
                      </div>
                      <img
                        src={a.data}
                        alt={imageLabel(a, i)}
                        style={{ maxWidth: 200, maxHeight: 200, borderRadius: 8, display: 'block' }}
                      />
                      {onCompare && a.id && (
                        <Checkbox
                          checked={selected.includes(a.id)}
                          onChange={() => toggle(a.id!)}
                          style={{
                            position: 'absolute',
                            top: 22,
                            left: 4,
                            background: 'rgba(255,255,255,0.85)',
                            borderRadius: 4,
                            padding: 2,
                          }}
                        />
                      )}
                    </div>
                  );
                })}
              </div>
              {onCompare && atts.some((a) => a.id) && (
                <Space style={{ marginTop: 8 }}>
                  <Button
                    size="small"
                    icon={<SwapOutlined />}
                    disabled={compareDisabled || selected.length !== 2}
                    onClick={() => {
                      if (selected.length === 2) {
                        onCompare([selected[0], selected[1]]);
                        setSelected([]);
                      }
                    }}
                  >
                    对比这两张
                  </Button>
                  {selected.length > 0 && (
                    <span style={{ fontSize: 11, opacity: 0.7 }}>
                      已选 {selected.length}/2
                    </span>
                  )}
                </Space>
              )}
            </div>
          )}
        </div>
        <div style={{ marginLeft: 8, marginTop: 4 }}>
          <UserOutlined style={{ color: 'var(--signal)', fontSize: 18 }} />
        </div>
      </div>
    );
  }

  if (message.role === 'tool') {
    const toolCallId = message.tool_call_id;
    const result = message.content || '';
    const isError =
      result.toLowerCase().startsWith('error') ||
      result.toLowerCase().includes('"is_error":true');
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

  const attachedImages: ImageAttachment[] = message.tool_calls
    ? message.tool_calls.flatMap((tc) => toolResults?.get(tc.id)?.attachments ?? [])
    : [];
  return (
    <div style={{ display: 'flex', margin: '12px 0' }}>
      <div style={{ marginRight: 8, marginTop: 4 }}>
        <RobotOutlined style={{ color: 'var(--signal)', fontSize: 18 }} />
      </div>
      <div style={{ maxWidth: '80%', minWidth: 0 }}>
        {message.content && <MarkdownRenderer content={message.content} />}
        {attachedImages.length > 0 && (
          <div style={{ marginTop: 4, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {attachedImages.map((a, i) => (
              <img
                key={a.id || i}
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
