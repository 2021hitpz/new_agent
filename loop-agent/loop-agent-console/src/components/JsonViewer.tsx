// JSON 查看器组件

import { useState } from 'react';
import { Typography, Button, Tooltip } from 'antd';
import { CopyOutlined } from '@ant-design/icons';
import { message } from 'antd';

interface JsonViewerProps {
  data: unknown;
  collapsed?: boolean | number;
  copyable?: boolean;
}

export default function JsonViewer({ data, collapsed = false, copyable = true }: JsonViewerProps) {
  const [expanded, setExpanded] = useState(!collapsed);

  const jsonStr = JSON.stringify(data, null, 2);
  const displayStr = expanded ? jsonStr : jsonStr.slice(0, 200) + (jsonStr.length > 200 ? '...' : '');

  const handleCopy = () => {
    navigator.clipboard.writeText(jsonStr).then(() => {
      message.success('已复制到剪贴板');
    });
  };

  return (
    <div style={{ position: 'relative' }}>
      {copyable && (
        <Tooltip title="复制 JSON">
          <Button
            size="small"
            type="text"
            icon={<CopyOutlined />}
            onClick={handleCopy}
            style={{ position: 'absolute', top: -8, right: 0, zIndex: 1 }}
          />
        </Tooltip>
      )}
      <Typography.Text>
        <pre
          style={{
            margin: 0,
            padding: 8,
            background: 'var(--elevated)',
            border: '1px solid var(--border)',
            borderRadius: 4,
            fontSize: 12,
            overflow: 'auto',
            maxHeight: 400,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-all',
          }}
        >
          {displayStr}
        </pre>
      </Typography.Text>
      {jsonStr.length > 200 && (
        <Button type="link" size="small" onClick={() => setExpanded(!expanded)}>
          {expanded ? '收起' : '展开全部'}
        </Button>
      )}
    </div>
  );
}
