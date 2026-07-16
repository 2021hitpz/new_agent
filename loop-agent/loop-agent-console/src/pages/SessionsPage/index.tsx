// SessionsPage — Session 列表 + 创建 + 详情 + Fork

import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Card,
  Table,
  Button,
  Modal,
  Form,
  Input,
  Select,
  Drawer,
  Space,
  Tag,
  message,
  Popconfirm,
  Descriptions,
  Tabs,
} from 'antd';
import { PlusOutlined, ReloadOutlined, ForkOutlined, DeleteOutlined, MessageOutlined } from '@ant-design/icons';
import { useSessionStore } from '../../stores/sessionStore';
import { useAccountStore } from '../../stores/accountStore';
import { SessionSMAPI } from '../../api/session-manager';
import StatusBadge from '../../components/StatusBadge';
import JsonViewer from '../../components/JsonViewer';
import type { SessionListItem } from '../../types/session';
import type { ColumnsType } from 'antd/es/table';

export default function SessionsPage() {
  const navigate = useNavigate();
  const { sessions, loading, fetchSessions, createSession, forkSession, deleteSession, currentSessionAM, fetchSessionDetail, updateSessionConfig } =
    useSessionStore();
  const { accounts, fetchAccounts } = useAccountStore();
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [detailDrawerOpen, setDetailDrawerOpen] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [messages, setMessages] = useState<{ seq: number; role: string; content: string | null }[]>([]);
  const [createForm] = Form.useForm();
  const [configForm] = Form.useForm();

  useEffect(() => {
    fetchSessions();
    fetchAccounts();
  }, [fetchSessions, fetchAccounts]);

  const handleCreate = async () => {
    const values = await createForm.validateFields();
    const key = await createSession({
      account_id: values.account_id,
      name: values.name,
      worker_url: values.worker_url,
      system_prompt: values.system_prompt,
    });
    message.success(`会话创建成功: ${key}`);
    setCreateModalOpen(false);
    createForm.resetFields();
  };

  const handleViewDetail = async (key: string) => {
    setSelectedKey(key);
    await fetchSessionDetail(key);
    try {
      const msgs = await SessionSMAPI.getMessages(key);
      setMessages(msgs);
    } catch {
      setMessages([]);
    }
    setDetailDrawerOpen(true);
  };

  const handleFork = async (key: string) => {
    const newKey = await forkSession(key);
    message.success(`Fork 成功: ${newKey}`);
  };

  const handleDelete = async (key: string) => {
    await deleteSession(key);
    message.success('会话已删除');
  };

  const handleSaveConfig = async () => {
    if (!selectedKey) return;
    const values = await configForm.validateFields();
    let envVars: Record<string, string> | undefined;
    if (values.env_vars_json) {
      try {
        envVars = JSON.parse(values.env_vars_json);
      } catch {
        message.error('环境变量 JSON 格式错误');
        return;
      }
    }
    let tools: string[] | undefined;
    if (values.tools_str) {
      tools = values.tools_str.split(',').map((s: string) => s.trim()).filter(Boolean);
    }
    await updateSessionConfig(selectedKey, {
      worker_url: values.worker_url,
      tools,
      env_vars: envVars,
      name: values.name,
    });
    message.success('配置更新成功');
  };

  const columns: ColumnsType<SessionListItem> = [
    {
      title: '会话',
      dataIndex: 'key',
      width: 280,
      render: (_, record) => (
        <div>
          <div style={{ fontWeight: record.name ? 500 : 400 }}>
            {record.name || <code style={{ fontSize: 12 }}>{record.key}</code>}
          </div>
          {record.name && (
            <code style={{ fontSize: 11, color: 'var(--text-muted)' }}>{record.key}</code>
          )}
        </div>
      ),
    },
    { title: '账号 ID', dataIndex: 'account_id', width: 80 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 120,
      render: (status: string) => <StatusBadge status={status} />,
    },
    {
      title: 'Worker',
      dataIndex: 'worker_url',
      render: (v: string | null) => v || <Tag>未设置</Tag>,
    },
    { title: 'cutoff_seq', dataIndex: 'cutoff_seq', width: 100 },
    {
      title: '操作',
      width: 280,
      render: (_, record) => (
        <Space>
          <Button type="link" size="small" icon={<MessageOutlined />} onClick={() => navigate(`/chat/${record.key}`)}>
            聊天
          </Button>
          <Button type="link" size="small" onClick={() => handleViewDetail(record.key)}>
            详情
          </Button>
          <Button type="link" size="small" icon={<ForkOutlined />} onClick={() => handleFork(record.key)}>
            Fork
          </Button>
          <Popconfirm title="确定删除此会话？" onConfirm={() => handleDelete(record.key)}>
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Card
      title="会话管理"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => fetchSessions()}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateModalOpen(true)}>
            创建会话
          </Button>
        </Space>
      }
    >
      <Table
        columns={columns}
        dataSource={sessions}
        rowKey="key"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      {/* 创建会话 Modal */}
      <Modal
        title="创建会话"
        open={createModalOpen}
        onOk={handleCreate}
        onCancel={() => {
          setCreateModalOpen(false);
          createForm.resetFields();
        }}
      >
        <Form form={createForm} layout="vertical">
          <Form.Item name="name" label="会话名称（可选）">
            <Input placeholder="如：股票分析助手" />
          </Form.Item>
          <Form.Item name="account_id" label="账号" rules={[{ required: true }]}>
            <Select
              placeholder="选择账号"
              options={accounts.map((a) => ({ label: `${a.id}: ${a.name}`, value: a.id }))}
            />
          </Form.Item>
          <Form.Item name="worker_url" label="Worker URL（可选）">
            <Input placeholder="http://127.0.0.1:28082" />
          </Form.Item>
          <Form.Item name="system_prompt" label="系统提示词（可选）">
            <Input.TextArea rows={3} placeholder="你是一个有帮助的助手..." />
          </Form.Item>
        </Form>
      </Modal>

      {/* 会话详情 Drawer */}
      <Drawer
        title={`会话详情: ${selectedKey}`}
        open={detailDrawerOpen}
        onClose={() => setDetailDrawerOpen(false)}
        width={720}
      >
        {currentSessionAM && (
          <Tabs
            items={[
              {
                key: 'info',
                label: '基本信息',
                children: (
                  <Descriptions column={1} bordered size="small">
                    <Descriptions.Item label="Key">{currentSessionAM.key}</Descriptions.Item>
                    <Descriptions.Item label="账号 ID">{currentSessionAM.account_id}</Descriptions.Item>
                    <Descriptions.Item label="状态">
                      <StatusBadge status={currentSessionAM.status} />
                    </Descriptions.Item>
                    <Descriptions.Item label="Worker URL">
                      {currentSessionAM.worker_url || '未设置'}
                    </Descriptions.Item>
                    <Descriptions.Item label="cutoff_seq">{currentSessionAM.cutoff_seq}</Descriptions.Item>
                    <Descriptions.Item label="工具列表">
                      {currentSessionAM.tools?.length > 0
                        ? currentSessionAM.tools.map((t) => <Tag key={t}>{t}</Tag>)
                        : '无'}
                    </Descriptions.Item>
                    <Descriptions.Item label="环境变量">
                      {currentSessionAM.env_vars && Object.keys(currentSessionAM.env_vars).length > 0 ? (
                        <JsonViewer data={currentSessionAM.env_vars} collapsed />
                      ) : (
                        '无'
                      )}
                    </Descriptions.Item>
                    {currentSessionAM.model_config && (
                      <Descriptions.Item label="模型配置">
                        <JsonViewer data={currentSessionAM.model_config} collapsed />
                      </Descriptions.Item>
                    )}
                  </Descriptions>
                ),
              },
              {
                key: 'messages',
                label: '消息历史',
                children: (
                  <div style={{ maxHeight: 500, overflow: 'auto' }}>
                    {messages.length > 0 ? (
                      messages.map((m) => (
                        <div
                          key={m.seq}
                          style={{
                            marginBottom: 8,
                            padding: 8,
                            background: 'var(--elevated)',
                            border: '1px solid var(--border)',
                            borderRadius: 4,
                          }}
                        >
                          <Tag>
                            #{m.seq} {m.role}
                          </Tag>
                          <div style={{ marginTop: 4, fontSize: 13, whiteSpace: 'pre-wrap' }}>
                            {m.content?.slice(0, 500) || '(空)'}
                          </div>
                        </div>
                      ))
                    ) : (
                      <p style={{ color: 'var(--text-muted)' }}>暂无消息</p>
                    )}
                  </div>
                ),
              },
              {
                key: 'config',
                label: '更新配置',
                children: (
                  <Form
                    form={configForm}
                    layout="vertical"
                    initialValues={{
                      worker_url: currentSessionAM.worker_url || '',
                      tools_str: currentSessionAM.tools?.join(', ') || '',
                      name: currentSessionAM.name || '',
                    }}
                  >
                    <Form.Item name="name" label="会话名称">
                      <Input placeholder="会话名称" />
                    </Form.Item>
                    <Form.Item name="worker_url" label="Worker URL">
                      <Input />
                    </Form.Item>
                    <Form.Item name="tools_str" label="工具列表 (逗号分隔)">
                      <Input placeholder="fs.read, fs.write, process.exec" />
                    </Form.Item>
                    <Form.Item name="env_vars_json" label="环境变量 (JSON)">
                      <Input.TextArea rows={4} placeholder='{"API_KEY": "xxx"}' />
                    </Form.Item>
                    <Button type="primary" onClick={handleSaveConfig}>
                      保存配置
                    </Button>
                  </Form>
                ),
              },
            ]}
          />
        )}
      </Drawer>
    </Card>
  );
}
