// ToolServersPage — 工具服务器注册 + 列表

import { useEffect, useState } from 'react';
import {
  Card,
  Table,
  Button,
  Modal,
  Form,
  Input,
  Space,
  Alert,
  message,
} from 'antd';
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons';
import { useToolStore } from '../../stores/toolStore';
import type { ToolServer } from '../../types/tool';
import type { ColumnsType } from 'antd/es/table';

export default function ToolServersPage() {
  const { toolServers, loading, lastRegisterResult, fetchToolServers, registerToolServer } = useToolStore();
  const [modalOpen, setModalOpen] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    fetchToolServers();
  }, [fetchToolServers]);

  const handleRegister = async () => {
    const values = await form.validateFields();
    await registerToolServer({ url: values.url, name: values.name });
    message.success('注册成功');
    setModalOpen(false);
    form.resetFields();
  };

  const columns: ColumnsType<ToolServer> = [
    { title: 'ID', dataIndex: 'id', width: 60 },
    { title: '名称', dataIndex: 'name', width: 150 },
    {
      title: 'URL',
      dataIndex: 'url',
      render: (url: string) => <code style={{ fontSize: 12 }}>{url}</code>,
    },
  ];

  return (
    <Card
      title="工具服务器"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => fetchToolServers()}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            注册服务器
          </Button>
        </Space>
      }
    >
      {lastRegisterResult && (
        <Alert
          type={lastRegisterResult.conflicts.length > 0 ? 'warning' : 'success'}
          showIcon
          style={{ marginBottom: 16 }}
          message={`注册 ${lastRegisterResult.name}: ${lastRegisterResult.registered_tools.length} 个工具, ${lastRegisterResult.registered_groups.length} 个分组`}
          description={
            lastRegisterResult.conflicts.length > 0 ? (
              <ul style={{ margin: 0, paddingLeft: 20 }}>
                {lastRegisterResult.conflicts.map((c, i) => (
                  <li key={i}>
                    {c.tool_name}: {c.old_server} → {c.new_server}
                  </li>
                ))}
              </ul>
            ) : undefined
          }
          closable
        />
      )}

      <Table
        columns={columns}
        dataSource={toolServers}
        rowKey="id"
        loading={loading}
        pagination={false}
      />

      <Modal
        title="注册工具服务器"
        open={modalOpen}
        onOk={handleRegister}
        onCancel={() => {
          setModalOpen(false);
          form.resetFields();
        }}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="url" label="服务器 URL" rules={[{ required: true }]}>
            <Input placeholder="http://127.0.0.1:38083" />
          </Form.Item>
          <Form.Item name="name" label="名称（可选）">
            <Input placeholder="core-tool-server" />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
