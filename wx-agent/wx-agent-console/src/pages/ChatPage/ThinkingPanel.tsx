// ThinkingPanel —— 思考过程展示

import { Collapse } from 'antd';
import { BulbOutlined } from '@ant-design/icons';

interface ThinkingPanelProps {
  content: string;
  defaultExpanded?: boolean;
}

export default function ThinkingPanel({ content, defaultExpanded = false }: ThinkingPanelProps) {
  if (!content) return null;

  return (
    <Collapse
      size="small"
      defaultActiveKey={defaultExpanded ? ['1'] : []}
      style={{ margin: '4px 0', background: '#fffbe6', border: '1px solid #ffe58f' }}
      items={[
        {
          key: '1',
          label: (
            <span style={{ color: '#d48806', fontSize: 13 }}>
              <BulbOutlined /> 思考过程
            </span>
          ),
          children: (
            <div
              style={{
                whiteSpace: 'pre-wrap',
                fontSize: 13,
                color: '#8c8c8c',
                fontStyle: 'italic',
                lineHeight: 1.6,
              }}
            >
              {content}
            </div>
          ),
        },
      ]}
    />
  );
}
