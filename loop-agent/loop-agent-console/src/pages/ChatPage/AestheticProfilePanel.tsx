// AestheticProfilePanel —— 右侧审美画像管理

import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Empty,
  InputNumber,
  List,
  Popconfirm,
  Select,
  Space,
  Tag,
  Typography,
  message,
} from 'antd';
import { DeleteOutlined, ReloadOutlined } from '@ant-design/icons';
import { AestheticAPI, type AestheticPreference, type FeedbackEvent } from '../../api/session-manager';

interface Props {
  accountId: number | null;
}

export default function AestheticProfilePanel({ accountId }: Props) {
  const [prefs, setPrefs] = useState<AestheticPreference[]>([]);
  const [events, setEvents] = useState<FeedbackEvent[]>([]);
  const [sceneFilter, setSceneFilter] = useState<string | undefined>();
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    if (!accountId) return;
    setLoading(true);
    try {
      const [p, e] = await Promise.all([
        AestheticAPI.list(accountId, sceneFilter),
        AestheticAPI.listFeedback(accountId, 10),
      ]);
      setPrefs(p);
      setEvents(e);
    } catch {
      message.error('加载审美画像失败');
    } finally {
      setLoading(false);
    }
  }, [accountId, sceneFilter]);

  useEffect(() => {
    load();
  }, [load]);

  if (!accountId) {
    return (
      <div style={{ padding: 12 }}>
        <Empty description="请先选择会话" image={Empty.PRESENTED_IMAGE_SIMPLE} />
      </div>
    );
  }

  return (
    <div style={{ height: '100%', overflow: 'auto', padding: 12 }}>
      <Space style={{ marginBottom: 12, width: '100%', justifyContent: 'space-between' }}>
        <Select
          allowClear
          placeholder="场景筛选"
          style={{ width: 140 }}
          value={sceneFilter}
          onChange={(v) => setSceneFilter(v)}
          options={[
            'global',
            'portrait',
            'street',
            'landscape',
            'travel',
            'food',
            'other',
          ].map((s) => ({ value: s, label: s }))}
        />
        <Space>
          <Button size="small" icon={<ReloadOutlined />} onClick={load} loading={loading} />
          <Popconfirm
            title="确认清空全部审美画像？"
            onConfirm={async () => {
              await AestheticAPI.clear(accountId);
              message.success('已清空');
              load();
            }}
          >
            <Button size="small" danger>
              清空
            </Button>
          </Popconfirm>
        </Space>
      </Space>

      {prefs.length === 0 ? (
        <Empty description="暂无审美偏好" image={Empty.PRESENTED_IMAGE_SIMPLE} />
      ) : (
        <List
          size="small"
          dataSource={prefs}
          renderItem={(item) => (
            <List.Item
              actions={[
                <Popconfirm
                  key="del"
                  title="删除这条偏好？"
                  onConfirm={async () => {
                    await AestheticAPI.remove(accountId, item.id);
                    load();
                  }}
                >
                  <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                </Popconfirm>,
              ]}
            >
              <List.Item.Meta
                title={
                  <Space wrap size={4}>
                    <Tag>{item.scene}</Tag>
                    <Typography.Text strong>
                      {item.dimension}:{item.value}
                    </Typography.Text>
                  </Space>
                }
                description={
                  <div>
                    <div style={{ marginBottom: 4 }}>
                      score{' '}
                      <InputNumber
                        size="small"
                        min={-1}
                        max={1}
                        step={0.1}
                        value={item.score}
                        onChange={async (v) => {
                          if (v === null) return;
                          await AestheticAPI.patch(accountId, item.id, { score: v });
                          message.success('已更新');
                          load();
                        }}
                      />
                      <span style={{ marginLeft: 8, opacity: 0.7 }}>
                        conf {item.confidence.toFixed(2)}
                      </span>
                    </div>
                    <Typography.Paragraph
                      type="secondary"
                      style={{ marginBottom: 0, fontSize: 12 }}
                      ellipsis={{ rows: 2 }}
                    >
                      {item.last_reason || '—'}
                    </Typography.Paragraph>
                  </div>
                }
              />
            </List.Item>
          )}
        />
      )}

      <Typography.Title level={5} style={{ marginTop: 16, fontSize: 13 }}>
        最近反馈
      </Typography.Title>
      {events.length === 0 ? (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          暂无反馈事件
        </Typography.Text>
      ) : (
        <List
          size="small"
          dataSource={events}
          renderItem={(ev) => (
            <List.Item>
              <Typography.Text style={{ fontSize: 12 }}>
                {ev.created_at ? new Date(ev.created_at).toLocaleString() : ''} ·{' '}
                {ev.feedback_text}
              </Typography.Text>
            </List.Item>
          )}
        />
      )}
    </div>
  );
}
