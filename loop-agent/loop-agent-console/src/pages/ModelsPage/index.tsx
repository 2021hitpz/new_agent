// ModelsPage — 模型管理（provider 列表/增删改/设默认/测试连通性）

import { useEffect, useState } from 'react';
import {
  Card,
  Button,
  Space,
  Tag,
  Modal,
  Form,
  Input,
  Select,
  InputNumber,
  Switch,
  Tooltip,
  Popconfirm,
  message,
  Spin,
  Alert,
} from 'antd';
import {
  PlusOutlined,
  ReloadOutlined,
  EditOutlined,
  DeleteOutlined,
  ThunderboltOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  StarOutlined,
  StarFilled,
} from '@ant-design/icons';
import { useLlmStore } from '../../stores/llmStore';
import type { LlmProviderConfig, ProviderType } from '../../types/llm';

const PROVIDER_COLORS: Record<ProviderType, string> = {
  openai: 'green',
  anthropic: 'purple',
  mock: 'default',
};

export default function ModelsPage() {
  const {
    config,
    loading,
    testResult,
    testingProvider,
    fetchConfig,
    setDefault,
    addProvider,
    updateProvider,
    deleteProvider,
    testProvider,
  } = useLlmStore();

  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editingName, setEditingName] = useState<string | null>(null);
  const [form] = Form.useForm();
  const [testModalOpen, setTestModalOpen] = useState(false);
  const [testMessage, setTestMessage] = useState('你好，请用一句话介绍你自己。');

  useEffect(() => {
    fetchConfig();
  }, [fetchConfig]);

  const handleAdd = () => {
    setEditingName(null);
    form.resetFields();
    form.setFieldsValue({
      provider: 'openai',
      temperature: 0.7,
      auth_header: '',
      use_auth_header: false,
    });
    setEditModalOpen(true);
  };

  const handleEdit = (name: string, prov: LlmProviderConfig) => {
    setEditingName(name);
    form.setFieldsValue({
      name,
      provider: prov.provider,
      api_key: prov.api_key || '',
      base_url: prov.base_url || '',
      model: prov.model || '',
      temperature: prov.temperature ?? 0.7,
      auth_header: prov.auth_header || '',
      use_auth_header: !!prov.auth_header,
    });
    setEditModalOpen(true);
  };

  const handleSave = async () => {
    const values = await form.validateFields();
    const provConfig: LlmProviderConfig = {
      provider: values.provider,
      api_key: values.api_key || undefined,
      base_url: values.base_url || undefined,
      model: values.model || undefined,
      temperature: values.temperature,
    };
    // 自定义 auth header
    if (values.use_auth_header && values.auth_header) {
      provConfig.auth_header = values.auth_header;
    }
    // extra_headers JSON
    if (values.extra_headers_json) {
      try {
        provConfig.extra_headers = JSON.parse(values.extra_headers_json);
      } catch {
        message.error('额外 Headers JSON 格式错误');
        return;
      }
    }

    const name = values.name;
    if (editingName) {
      await updateProvider(editingName, provConfig);
      message.success(`已更新: ${name}`);
    } else {
      await addProvider(name, provConfig);
      message.success(`已添加: ${name}`);
    }
    setEditModalOpen(false);
  };

  const handleTest = async (name: string) => {
    setTestModalOpen(true);
    await testProvider(name);
  };

  const handleDelete = async (name: string) => {
    await deleteProvider(name);
    message.success(`已删除: ${name}`);
  };

  const handleSetDefault = async (name: string) => {
    await setDefault(name);
    message.success(`已设为默认: ${name}`);
  };

  const providers = config?.providers || {};
  const defaultProvider = config?.default || '';

  return (
    <Card
      title="模型管理"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => fetchConfig()}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={handleAdd}>
            添加 Provider
          </Button>
        </Space>
      }
    >
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="模型配置说明"
        description={
          <div style={{ fontSize: 13 }}>
            <p style={{ margin: '4px 0' }}>
              • <b>auth_header</b>：自定义认证 header 名。标准 OpenAI 用 <code>Authorization: Bearer</code>，内部网关可能用 <code>api-key</code>。
            </p>
            <p style={{ margin: '4px 0' }}>
              • <b>api_key</b>：可直接填 key 或用 <code>$&#123;ENV_VAR&#125;</code> 引用环境变量。
            </p>
            <p style={{ margin: '4px 0' }}>
              • 修改后需重启 SM 生效（SM 启动时加载 llm_config.yaml）。
            </p>
          </div>
        }
      />

      <Spin spinning={loading}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(380px, 1fr))', gap: 16 }}>
          {Object.entries(providers).map(([name, prov]) => (
            <Card
              key={name}
              size="small"
              title={
                <Space>
                  <Tag color={PROVIDER_COLORS[prov.provider] || 'default'}>{prov.provider}</Tag>
                  <strong>{name}</strong>
                  {defaultProvider === name && (
                    <Tag color="gold" icon={<StarFilled />}>默认</Tag>
                  )}
                </Space>
              }
              actions={[
                <Tooltip title="测试连通性" key="test">
                  <Button
                    type="text"
                    size="small"
                    icon={<ThunderboltOutlined />}
                    loading={testingProvider === name}
                    onClick={() => handleTest(name)}
                  >
                    测试
                  </Button>
                </Tooltip>,
                <Tooltip title="编辑" key="edit">
                  <Button
                    type="text"
                    size="small"
                    icon={<EditOutlined />}
                    onClick={() => handleEdit(name, prov)}
                  />
                </Tooltip>,
                <Tooltip title="设为默认" key="default">
                  <Button
                    type="text"
                    size="small"
                    icon={defaultProvider === name ? <StarFilled style={{ color: 'var(--amber)' }} /> : <StarOutlined />}
                    disabled={defaultProvider === name}
                    onClick={() => handleSetDefault(name)}
                  />
                </Tooltip>,
                <Popconfirm
                  key="delete"
                  title={`确定删除 ${name}？`}
                  onConfirm={() => handleDelete(name)}
                >
                  <Button type="text" size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>,
              ]}
            >
              <div style={{ fontSize: 13, lineHeight: 2 }}>
                <div>
                  <span style={{ color: 'var(--text-muted)' }}>模型: </span>
                  <code>{prov.model || '-'}</code>
                </div>
                <div>
                  <span style={{ color: 'var(--text-muted)' }}>Base URL: </span>
                  <code style={{ fontSize: 12, wordBreak: 'break-all' }}>
                    {prov.base_url || '-'}
                  </code>
                </div>
                <div>
                  <span style={{ color: 'var(--text-muted)' }}>API Key: </span>
                  <code>{prov.api_key ? prov.api_key.slice(0, 8) + '****' : '-'}</code>
                </div>
                {prov.auth_header && (
                  <div>
                    <span style={{ color: 'var(--text-muted)' }}>Auth Header: </span>
                    <Tag color="cyan">{prov.auth_header}</Tag>
                  </div>
                )}
                <div>
                  <span style={{ color: 'var(--text-muted)' }}>Temperature: </span>
                  {prov.temperature ?? '-'}
                </div>
              </div>
            </Card>
          ))}
        </div>
      </Spin>

      {/* 编辑/添加 Provider Modal */}
      <Modal
        title={editingName ? `编辑: ${editingName}` : '添加 Provider'}
        open={editModalOpen}
        onOk={handleSave}
        onCancel={() => setEditModalOpen(false)}
        width={560}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="Provider 名称" rules={[{ required: true }]}>
            <Input placeholder="tal-ai-service" disabled={!!editingName} />
          </Form.Item>
          <Form.Item name="provider" label="Provider 类型" rules={[{ required: true }]}>
            <Select
              options={[
                { label: 'OpenAI 兼容', value: 'openai' },
                { label: 'Anthropic', value: 'anthropic' },
                { label: 'Mock（测试）', value: 'mock' },
              ]}
            />
          </Form.Item>
          <Form.Item name="base_url" label="Base URL">
            <Input placeholder="https://api.openai.com/v1" />
          </Form.Item>
          <Form.Item name="model" label="模型名">
            <Input placeholder="gpt-4o-mini / deepseek-v4-flash" />
          </Form.Item>
          <Form.Item name="api_key" label="API Key">
            <Input.Password placeholder="sk-xxx 或 ${ENV_VAR}" />
          </Form.Item>
          <Form.Item name="temperature" label="Temperature">
            <InputNumber min={0} max={2} step={0.1} style={{ width: 120 }} />
          </Form.Item>
          <Form.Item name="use_auth_header" label="使用自定义 Auth Header" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item
            noStyle
            shouldUpdate={(prev, curr) => prev.use_auth_header !== curr.use_auth_header}
          >
            {({ getFieldValue }) =>
              getFieldValue('use_auth_header') ? (
                <Form.Item name="auth_header" label="Auth Header 名称" rules={[{ required: true }]}>
                  <Input placeholder="api-key" />
                </Form.Item>
              ) : null
            }
          </Form.Item>
          <Form.Item name="extra_headers_json" label="额外 Headers (JSON，可选)">
            <Input.TextArea rows={2} placeholder='{"X-Custom-Header": "value"}' />
          </Form.Item>
        </Form>
      </Modal>

      {/* 测试结果 Modal */}
      <Modal
        title="Provider 测试"
        open={testModalOpen}
        onCancel={() => setTestModalOpen(false)}
        footer={<Button onClick={() => setTestModalOpen(false)}>关闭</Button>}
        width={600}
      >
        <div style={{ marginBottom: 16 }}>
          <Input.TextArea
            value={testMessage}
            onChange={(e) => setTestMessage(e.target.value)}
            rows={2}
            placeholder="测试消息"
          />
        </div>
        {testingProvider && (
          <div style={{ textAlign: 'center', padding: 24 }}>
            <Spin tip="测试中..." />
          </div>
        )}
        {!testingProvider && testResult && (
          <div>
            {testResult.ok ? (
              <Alert
                type="success"
                showIcon
                icon={<CheckCircleOutlined />}
                message="连通性测试成功"
                description={
                  <div>
                    {testResult.usage && (
                      <p style={{ marginBottom: 8 }}>
                        Token 用量: {testResult.usage.total_tokens}
                        (prompt: {testResult.usage.prompt_tokens}, completion: {testResult.usage.completion_tokens})
                      </p>
                    )}
                    <p style={{ marginBottom: 0 }}>LLM 回复:</p>
                    <pre
                      style={{
                        background: 'var(--elevated)',
                        border: '1px solid var(--border)',
                        padding: 12,
                        borderRadius: 6,
                        maxHeight: 300,
                        overflow: 'auto',
                        whiteSpace: 'pre-wrap',
                        fontSize: 13,
                      }}
                    >
                      {testResult.response}
                    </pre>
                  </div>
                }
              />
            ) : (
              <Alert
                type="error"
                showIcon
                icon={<CloseCircleOutlined />}
                message="连通性测试失败"
                description={testResult.error}
              />
            )}
          </div>
        )}
      </Modal>
    </Card>
  );
}
