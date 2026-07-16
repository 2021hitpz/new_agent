// WorkersPage — Worker 列表 + 文件浏览器 + 进程列表

import { useEffect, useState } from 'react';
import {
  Card,
  Table,
  Button,
  Modal,
  Form,
  Input,
  Select,
  Space,
  Tag,
  Tabs,
  Breadcrumb,
  List,
  Spin,
  message,
} from 'antd';
import {
  PlusOutlined,
  ReloadOutlined,
  FolderOutlined,
  FileOutlined,
  HomeOutlined,
} from '@ant-design/icons';
import { useWorkerStore } from '../../stores/workerStore';
import { formatSize, formatTime } from '../../utils/format';
import type { Worker } from '../../types/worker';
import type { ColumnsType } from 'antd/es/table';

export default function WorkersPage() {
  const {
    workers,
    loading,
    dirEntries,
    fileContent,
    fileLoading,
    processes,
    currentPath,
    fetchWorkers,
    registerWorker,
    browseDir,
    readFile,
    fetchProcesses,
  } = useWorkerStore();
  const [modalOpen, setModalOpen] = useState(false);
  const [form] = Form.useForm();
  const [selectedWorker, setSelectedWorker] = useState<Worker | null>(null);

  useEffect(() => {
    fetchWorkers();
  }, [fetchWorkers]);

  const handleRegister = async () => {
    const values = await form.validateFields();
    await registerWorker({
      name: values.name,
      worker_url: values.worker_url,
      type: values.type,
    });
    message.success('Worker 注册成功');
    setModalOpen(false);
    form.resetFields();
  };

  const handleSelectWorker = async (worker: Worker) => {
    setSelectedWorker(worker);
    await Promise.all([
      browseDir(worker.worker_url, '.'),
      fetchProcesses(worker.worker_url),
    ]);
  };

  const handleBrowse = async (path: string) => {
    if (!selectedWorker) return;
    await browseDir(selectedWorker.worker_url, path);
  };

  const handleReadFile = async (path: string) => {
    if (!selectedWorker) return;
    await readFile(selectedWorker.worker_url, path);
  };

  // 面包屑路径
  const pathParts = currentPath.split('/').filter(Boolean);
  const breadcrumbItems = [
    {
      title: <span onClick={() => handleBrowse('.')} style={{ cursor: 'pointer' }}><HomeOutlined /> /</span>,
    },
    ...pathParts.map((part, i) => {
      const fullPath = pathParts.slice(0, i + 1).join('/');
      return {
        title: <span onClick={() => handleBrowse(fullPath)} style={{ cursor: 'pointer' }}>{part}</span>,
      };
    }),
  ];

  const columns: ColumnsType<Worker> = [
    { title: 'ID', dataIndex: 'id', width: 60 },
    { title: '名称', dataIndex: 'name', width: 150 },
    {
      title: 'URL',
      dataIndex: 'worker_url',
      render: (url: string) => <code style={{ fontSize: 12 }}>{url}</code>,
    },
    {
      title: '类型',
      dataIndex: 'type',
      width: 100,
      render: (t: string) => <Tag color={t === 'k8s' ? 'blue' : t === 'remote' ? 'orange' : 'green'}>{t}</Tag>,
    },
    {
      title: '操作',
      width: 100,
      render: (_, record) => (
        <Button type="link" onClick={() => handleSelectWorker(record)}>
          浏览
        </Button>
      ),
    },
  ];

  return (
    <Card
      title="Worker 管理"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => fetchWorkers()}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            注册 Worker
          </Button>
        </Space>
      }
    >
      <Table
        columns={columns}
        dataSource={workers}
        rowKey="id"
        loading={loading}
        pagination={false}
      />

      {/* Worker 详情 Modal */}
      <Modal
        title={selectedWorker ? `Worker: ${selectedWorker.name}` : ''}
        open={!!selectedWorker}
        onCancel={() => setSelectedWorker(null)}
        footer={null}
        width={900}
      >
        {selectedWorker && (
          <Tabs
            items={[
              {
                key: 'fs',
                label: '文件浏览',
                children: (
                  <div style={{ maxHeight: 500, overflow: 'auto' }}>
                    <Breadcrumb items={breadcrumbItems} style={{ marginBottom: 12 }} />
                    <Spin spinning={fileLoading}>
                      <List
                        dataSource={dirEntries}
                        renderItem={(entry) => (
                          <List.Item
                            style={{ cursor: 'pointer', padding: '6px 12px' }}
                            onClick={() =>
                              entry.is_dir ? handleBrowse(entry.path) : handleReadFile(entry.path)
                            }
                          >
                            <Space>
                              {entry.is_dir ? (
                                <FolderOutlined style={{ color: 'var(--signal)' }} />
                              ) : (
                                <FileOutlined />
                              )}
                              <span>{entry.name}</span>
                              {!entry.is_dir && (
                                <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>
                                  {formatSize(entry.size)}
                                </span>
                              )}
                            </Space>
                          </List.Item>
                        )}
                        locale={{ emptyText: '空目录' }}
                      />
                    </Spin>
                    {fileContent && (
                      <div style={{ marginTop: 16 }}>
                        <h4>
                          {fileContent.path} ({fileContent.total_lines} 行)
                        </h4>
                        <pre
                          style={{
                            background: 'var(--elevated)',
                            border: '1px solid var(--border)',
                            padding: 12,
                            borderRadius: 6,
                            maxHeight: 300,
                            overflow: 'auto',
                            fontSize: 12,
                          }}
                        >
                          {fileContent.content}
                        </pre>
                      </div>
                    )}
                  </div>
                ),
              },
              {
                key: 'processes',
                label: '进程列表',
                children: (
                  <Table
                    size="small"
                    dataSource={processes}
                    rowKey="pid"
                    pagination={false}
                    scroll={{ y: 400 }}
                    columns={[
                      { title: 'PID', dataIndex: 'pid', width: 80 },
                      { title: '命令', dataIndex: 'command', ellipsis: true },
                      {
                        title: '状态',
                        dataIndex: 'finished',
                        width: 100,
                        render: (finished: boolean, record) =>
                          finished ? (
                            <Tag color={record.exit_code === 0 ? 'success' : 'error'}>
                              exit {record.exit_code}
                            </Tag>
                          ) : (
                            <Tag color="processing">运行中</Tag>
                          ),
                      },
                      {
                        title: '启动时间',
                        dataIndex: 'started_at',
                        width: 160,
                        render: (ts: number) => formatTime(ts),
                      },
                    ]}
                  />
                ),
              },
            ]}
          />
        )}
      </Modal>

      {/* 注册 Worker Modal */}
      <Modal
        title="注册 Worker"
        open={modalOpen}
        onOk={handleRegister}
        onCancel={() => {
          setModalOpen(false);
          form.resetFields();
        }}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input placeholder="local" />
          </Form.Item>
          <Form.Item name="worker_url" label="Worker URL" rules={[{ required: true }]}>
            <Input placeholder="http://127.0.0.1:28082" />
          </Form.Item>
          <Form.Item name="type" label="类型" initialValue="local">
            <Select
              options={[
                { label: 'local', value: 'local' },
                { label: 'k8s', value: 'k8s' },
                { label: 'remote', value: 'remote' },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
