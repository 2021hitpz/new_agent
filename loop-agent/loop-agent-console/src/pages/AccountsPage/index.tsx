// AccountsPage — Account CRUD + 环境变量编辑器

import { useEffect, useState } from 'react';
import {
  Card,
  Table,
  Button,
  Modal,
  Form,
  Input,
  Drawer,
  Space,
  Tag,
  message,
  Divider,
  Checkbox,
} from 'antd';
import { PlusOutlined, ReloadOutlined, EditOutlined } from '@ant-design/icons';
import { useAccountStore } from '../../stores/accountStore';
import JsonViewer from '../../components/JsonViewer';
import type { AccountSummary } from '../../types/account';
import type { ColumnsType } from 'antd/es/table';

export default function AccountsPage() {
  const { accounts, loading, fetchAccounts, fetchAccount, currentAccount, createAccount, updateAccountConfig, setEnvVar } =
    useAccountStore();
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [detailDrawerOpen, setDetailDrawerOpen] = useState(false);
  const [envModalOpen, setEnvModalOpen] = useState(false);
  const [envForm] = Form.useForm();
  const [createForm] = Form.useForm();
  const [configForm] = Form.useForm();
  const [selectedId, setSelectedId] = useState<number | null>(null);

  useEffect(() => {
    fetchAccounts();
  }, [fetchAccounts]);

  const handleCreate = async () => {
    const values = await createForm.validateFields();
    await createAccount(values);
    message.success('账号创建成功');
    setCreateModalOpen(false);
    createForm.resetFields();
  };

  const handleViewDetail = async (id: number) => {
    setSelectedId(id);
    await fetchAccount(id);
    setDetailDrawerOpen(true);
  };

  const handleSaveConfig = async () => {
    if (selectedId === null) return;
    const values = await configForm.validateFields();
    // env_vars 从 JSON 字符串解析
    let envVars: Record<string, string> | undefined;
    if (values.env_vars_json) {
      try {
        envVars = JSON.parse(values.env_vars_json);
      } catch {
        message.error('环境变量 JSON 格式错误');
        return;
      }
    }
    await updateAccountConfig(selectedId, {
      default_worker_url: values.default_worker_url,
      default_model: values.default_model,
      env_vars: envVars,
    }, values.cascade);
    message.success('配置更新成功');
  };

  const handleSetEnvVar = async () => {
    if (selectedId === null) return;
    const values = await envForm.validateFields();
    await setEnvVar(selectedId, values.name, values.value);
    message.success('环境变量设置成功');
    setEnvModalOpen(false);
    envForm.resetFields();
  };

  const columns: ColumnsType<AccountSummary> = [
    { title: 'ID', dataIndex: 'id', width: 60 },
    { title: '名称', dataIndex: 'name' },
    {
      title: '默认 Worker',
      dataIndex: 'default_worker_url',
      render: (v: string | null) => v || <Tag>未设置</Tag>,
    },
    {
      title: '默认模型',
      dataIndex: 'default_model',
      render: (v: string | null) => v || <Tag>未设置</Tag>,
    },
    {
      title: '操作',
      width: 120,
      render: (_, record) => (
        <Button type="link" icon={<EditOutlined />} onClick={() => handleViewDetail(record.id)}>
          详情
        </Button>
      ),
    },
  ];

  return (
    <Card
      title="账号管理"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => fetchAccounts()}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateModalOpen(true)}>
            创建账号
          </Button>
        </Space>
      }
    >
      <Table
        columns={columns}
        dataSource={accounts}
        rowKey="id"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      {/* 创建账号 Modal */}
      <Modal
        title="创建账号"
        open={createModalOpen}
        onOk={handleCreate}
        onCancel={() => {
          setCreateModalOpen(false);
          createForm.resetFields();
        }}
      >
        <Form form={createForm} layout="vertical">
          <Form.Item name="name" label="账号名称" rules={[{ required: true }]}>
            <Input placeholder="test-account" />
          </Form.Item>
          <Form.Item name="default_worker_url" label="默认 Worker URL">
            <Input placeholder="http://127.0.0.1:28082" />
          </Form.Item>
          <Form.Item name="default_model" label="默认模型">
            <Input placeholder="gpt-4o-mini" />
          </Form.Item>
        </Form>
      </Modal>

      {/* 账号详情 Drawer */}
      <Drawer
        title={`账号详情 #${selectedId}`}
        open={detailDrawerOpen}
        onClose={() => setDetailDrawerOpen(false)}
        width={640}
      >
        {currentAccount && (
          <>
            <h3>基本信息</h3>
            <p>名称: {currentAccount.name}</p>
            <p>默认 Worker: {currentAccount.default_worker_url || '未设置'}</p>
            <p>默认模型: {currentAccount.default_model || '未设置'}</p>

            <Divider />

            <h3>环境变量</h3>
            <Space style={{ marginBottom: 12 }}>
              <Button type="primary" size="small" onClick={() => setEnvModalOpen(true)}>
                设置环境变量
              </Button>
            </Space>
            {Object.keys(currentAccount.env_vars || {}).length > 0 ? (
              <Table
                size="small"
                pagination={false}
                dataSource={Object.entries(currentAccount.env_vars).map(([name, value], i) => ({
                  key: i,
                  name,
                  value,
                }))}
                columns={[
                  { title: '名称', dataIndex: 'name', width: 200 },
                  { title: '值', dataIndex: 'value' },
                ]}
              />
            ) : (
              <p style={{ color: 'var(--text-muted)' }}>暂无环境变量</p>
            )}

            {currentAccount.extra_config && (
              <>
                <Divider />
                <h3>额外配置</h3>
                <JsonViewer data={currentAccount.extra_config} />
              </>
            )}

            <Divider />

            <h3>更新配置</h3>
            <Form
              form={configForm}
              layout="vertical"
              initialValues={{
                default_worker_url: currentAccount.default_worker_url || '',
                default_model: currentAccount.default_model || '',
                cascade: false,
              }}
            >
              <Form.Item name="default_worker_url" label="默认 Worker URL">
                <Input />
              </Form.Item>
              <Form.Item name="default_model" label="默认模型">
                <Input />
              </Form.Item>
              <Form.Item name="env_vars_json" label="环境变量 (JSON)">
                <Input.TextArea
                  rows={4}
                  placeholder='{"API_KEY": "xxx"}'
                />
              </Form.Item>
              <Form.Item name="cascade" label="级联更新到所有 session" valuePropName="checked">
                <Checkbox />
              </Form.Item>
              <Button type="primary" onClick={handleSaveConfig}>
                保存配置
              </Button>
            </Form>
          </>
        )}
      </Drawer>

      {/* 设置环境变量 Modal */}
      <Modal
        title="设置环境变量"
        open={envModalOpen}
        onOk={handleSetEnvVar}
        onCancel={() => {
          setEnvModalOpen(false);
          envForm.resetFields();
        }}
      >
        <Form form={envForm} layout="vertical">
          <Form.Item name="name" label="变量名" rules={[{ required: true }]}>
            <Input placeholder="API_KEY" />
          </Form.Item>
          <Form.Item name="value" label="变量值" rules={[{ required: true }]}>
            <Input.Password placeholder="sk-xxx" />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
