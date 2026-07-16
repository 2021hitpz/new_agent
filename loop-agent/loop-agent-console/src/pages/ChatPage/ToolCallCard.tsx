// ToolCallCard —— 工具调用折叠卡片

import { Collapse, Tag, Spin } from 'antd';
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  LoadingOutlined,
  ToolOutlined,
} from '@ant-design/icons';
import JsonViewer from '../../components/JsonViewer';
import { tryParseJson } from '../../utils/format';
import type { ToolCall } from '../../types/session';

interface ToolCallCardProps {
  toolCall: ToolCall;
  result?: string | null;
  isError?: boolean;
  loading?: boolean;
}

export default function ToolCallCard({ toolCall, result, isError, loading }: ToolCallCardProps) {
  const toolName = toolCall.function.name;
  let args: unknown;
  try {
    args = JSON.parse(toolCall.function.arguments);
  } catch {
    args = toolCall.function.arguments;
  }

  const header = (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <ToolOutlined style={{ color: 'var(--signal)' }} />
      <span style={{ fontWeight: 500 }}>{toolName}</span>
      {loading && <Spin indicator={<LoadingOutlined spin />} size="small" />}
      {result !== undefined && result !== null && !loading && (
        isError ? (
          <Tag color="error" icon={<CloseCircleOutlined />}>失败</Tag>
        ) : (
          <Tag color="success" icon={<CheckCircleOutlined />}>完成</Tag>
        )
      )}
    </div>
  );

  return (
    <Collapse
      size="small"
      className="tool-card"
      style={{ margin: '4px 0' }}
      items={[
        {
          key: '1',
          label: header,
          children: (
            <div>
              <div style={{ marginBottom: 8 }}>
                <strong style={{ fontSize: 12 }}>参数:</strong>
                <JsonViewer data={args} collapsed={false} copyable={false} />
              </div>
              {result !== undefined && result !== null && (
                <div>
                  <strong style={{ fontSize: 12 }}>{isError ? '错误:' : '结果:'}</strong>
                  <JsonViewer data={tryParseJson(result)} collapsed={true} copyable={false} />
                </div>
              )}
            </div>
          ),
        },
      ]}
    />
  );
}
