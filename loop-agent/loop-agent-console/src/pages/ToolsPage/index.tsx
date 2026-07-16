// ToolsPage — 工具注册表 + 工具组树

import { useEffect, useState } from 'react';
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  Tree,
  Input,
  Tabs,
} from 'antd';
import { ReloadOutlined, SearchOutlined } from '@ant-design/icons';
import { useToolStore } from '../../stores/toolStore';
import JsonViewer from '../../components/JsonViewer';
import type { ToolRegistryEntry } from '../../types/tool';
import type { ColumnsType } from 'antd/es/table';
import type { DataNode } from 'antd/es/tree';

export default function ToolsPage() {
  const { toolRegistry, loading, fetchToolRegistry } = useToolStore();
  const [search, setSearch] = useState('');

  useEffect(() => {
    fetchToolRegistry();
  }, [fetchToolRegistry]);

  const filtered = toolRegistry.filter((t) =>
    t.tool_name.toLowerCase().includes(search.toLowerCase()) ||
    (t.description?.toLowerCase().includes(search.toLowerCase()) ?? false)
  );

  // 构建工具组树
  const groupMap = new Map<string, ToolRegistryEntry[]>();
  const standalone: ToolRegistryEntry[] = [];
  for (const tool of toolRegistry) {
    if (tool.group_key) {
      const arr = groupMap.get(tool.group_key) || [];
      arr.push(tool);
      groupMap.set(tool.group_key, arr);
    } else if (tool.tool_type === 'group') {
      // group 定义本身
    } else {
      standalone.push(tool);
    }
  }

  const treeData: DataNode[] = [
    ...Array.from(groupMap.entries()).map(([group, tools]) => ({
      key: group,
      title: (
        <Space>
          <Tag color="purple">group</Tag>
          {group}
          <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>({tools.length})</span>
        </Space>
      ),
      children: tools.map((t) => ({
        key: t.tool_name,
        title: (
          <Space>
            <Tag color="blue">tool</Tag>
            {t.tool_name}
          </Space>
        ),
      })),
    })),
    ...standalone.map((t) => ({
      key: t.tool_name,
      title: (
        <Space>
          <Tag color="blue">tool</Tag>
          {t.tool_name}
        </Space>
      ),
    })),
  ];

  const columns: ColumnsType<ToolRegistryEntry> = [
    {
      title: '工具名',
      dataIndex: 'tool_name',
      width: 200,
      render: (name: string, record) => (
        <Space>
          {name}
          {record.tool_type === 'group' && <Tag color="purple">group</Tag>}
        </Space>
      ),
    },
    {
      title: '服务器',
      dataIndex: 'server_url',
      width: 250,
      render: (url: string) => <code style={{ fontSize: 12 }}>{url}</code>,
    },
    {
      title: '描述',
      dataIndex: 'description',
      ellipsis: true,
      render: (desc: string | null) => desc || <Tag>无</Tag>,
    },
    {
      title: '分组',
      dataIndex: 'group_key',
      width: 120,
      render: (g: string | null) => g ? <Tag color="purple">{g}</Tag> : <span style={{ color: 'var(--text-muted)' }}>-</span>,
    },
    {
      title: '需要环境变量',
      dataIndex: 'required_env',
      width: 150,
      render: (envs: string[]) =>
        envs.length > 0 ? envs.map((e) => <Tag key={e} color="orange">{e}</Tag>) : <span style={{ color: 'var(--text-muted)' }}>-</span>,
    },
    {
      title: '参数 Schema',
      width: 80,
      render: (_, record) => (
        <JsonViewer data={record.parameters} collapsed copyable={false} />
      ),
    },
  ];

  return (
    <Card
      title="工具注册表"
      extra={
        <Button icon={<ReloadOutlined />} onClick={() => fetchToolRegistry()}>
          刷新
        </Button>
      }
    >
      <Tabs
        items={[
          {
            key: 'table',
            label: '表格视图',
            children: (
              <>
                <Input
                  placeholder="搜索工具名或描述..."
                  prefix={<SearchOutlined />}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  style={{ width: 300, marginBottom: 16 }}
                  allowClear
                />
                <Table
                  columns={columns}
                  dataSource={filtered}
                  rowKey="tool_name"
                  loading={loading}
                  pagination={{ pageSize: 20 }}
                  scroll={{ x: 1000 }}
                />
              </>
            ),
          },
          {
            key: 'tree',
            label: '分组树视图',
            children: (
              <Tree
                treeData={treeData}
                defaultExpandAll
                showLine
                style={{ fontSize: 14 }}
              />
            ),
          },
        ]}
      />
    </Card>
  );
}
