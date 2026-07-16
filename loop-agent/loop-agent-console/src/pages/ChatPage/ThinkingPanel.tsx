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
      className="banner-amber"
      style={{ margin: '4px 0' }}
      items={[
        {
          key: '1',
          label: (
            <span style={{ color: 'var(--amber)', fontSize: 13 }}>
              <BulbOutlined /> 思考过程
            </span>
          ),
          children: (
            <div
              style={{
                whiteSpace: 'pre-wrap',
                fontSize: 13,
                color: 'var(--text-muted)',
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
