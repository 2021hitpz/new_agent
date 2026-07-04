// 状态徽章组件

import { Badge } from 'antd';
import { SESSION_STATUS_TEXT, SESSION_STATUS_COLOR, SSE_STATE_TEXT, SSE_STATE_COLOR } from '../utils/constants';

interface StatusBadgeProps {
  status: string;
  type?: 'session' | 'sse';
  size?: 'small' | 'default';
}

export default function StatusBadge({ status, type = 'session', size = 'default' }: StatusBadgeProps) {
  const textMap = type === 'session' ? SESSION_STATUS_TEXT : SSE_STATE_TEXT;
  const colorMap = type === 'session' ? SESSION_STATUS_COLOR : SSE_STATE_COLOR;

  const text = textMap[status] || status;
  const color = colorMap[status] || 'default';

  return (
    <Badge
      status={color as 'success' | 'processing' | 'default' | 'error' | 'warning'}
      text={size === 'small' ? text : <span style={{ fontSize: 13 }}>{text}</span>}
    />
  );
}
