// ConfigSyncPage — 配置查看 + 一键同步

import { useEffect } from 'react';
import { Card, Button, Space, Alert, Descriptions, message } from 'antd';
import { SyncOutlined, ReloadOutlined } from '@ant-design/icons';
import { useConfigStore } from '../../stores/configStore';
import JsonViewer from '../../components/JsonViewer';

export default function ConfigSyncPage() {
  const { config, syncResult, loading, fetchConfig, syncConfig } = useConfigStore();

  useEffect(() => {
    fetchConfig();
  }, [fetchConfig]);

  const handleSync = async () => {
    await syncConfig();
    message.success('配置同步完成');
  };

  return (
    <Card
      title="配置管理"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => fetchConfig()}>
            刷新
          </Button>
          <Button type="primary" icon={<SyncOutlined />} loading={loading} onClick={handleSync}>
            一键同步
          </Button>
        </Space>
      }
    >
      {syncResult && (
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 16 }}
          message={`同步完成：更新了 ${syncResult.sessions_updated} 个 session`}
          description={
            <Descriptions size="small" column={2}>
              <Descriptions.Item label="默认工具">
                {syncResult.default_tools.join(', ') || '无'}
              </Descriptions.Item>
              <Descriptions.Item label="系统提示词块数">
                {syncResult.system_prompt_blocks}
              </Descriptions.Item>
            </Descriptions>
          }
        />
      )}

      <h3>当前配置 (app_config.yaml)</h3>
      {config ? (
        <JsonViewer data={config} />
      ) : (
        <p style={{ color: 'var(--text-muted)' }}>{loading ? '加载中...' : '暂无配置'}</p>
      )}
    </Card>
  );
}
