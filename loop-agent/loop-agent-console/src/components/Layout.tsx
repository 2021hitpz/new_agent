// 全局布局组件 —— 侧边栏导航

import { useState } from 'react';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { Layout as AntLayout, Menu, theme } from 'antd';
import {
  MessageOutlined,
  UserOutlined,
  ClusterOutlined,
  ToolOutlined,
  DesktopOutlined,
  ApiOutlined,
  BookOutlined,
  SettingOutlined,
  BulbOutlined,
  BulbFilled,
  RobotOutlined,
} from '@ant-design/icons';
import { Button, Space, Tooltip } from 'antd';
import { useThemeStore } from '../stores/themeStore';

const { Header, Sider, Content } = AntLayout;

const menuItems = [
  { key: '/chat', icon: <MessageOutlined />, label: '聊天' },
  { key: '/accounts', icon: <UserOutlined />, label: '账号' },
  { key: '/sessions', icon: <ClusterOutlined />, label: '会话' },
  { key: '/tools', icon: <ToolOutlined />, label: '工具' },
  { key: '/tool-servers', icon: <ApiOutlined />, label: '工具服务器' },
  { key: '/workers', icon: <DesktopOutlined />, label: 'Worker' },
  { key: '/skills', icon: <BookOutlined />, label: 'Skill' },
  { key: '/models', icon: <RobotOutlined />, label: '模型' },
  { key: '/config', icon: <SettingOutlined />, label: '配置' },
];

// 小 loop SVG 图标 —— 呼应 Agent Loop 回环概念
function LoopIcon({ size = 18 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.83.94 6.6 2.5" />
      <path d="M21 3v6h-6" />
    </svg>
  );
}

export default function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { token } = theme.useToken();
  const { mode, toggle } = useThemeStore();

  // 当前选中的菜单项（取第一级路径）
  const selectedKey = '/' + location.pathname.split('/')[1];
  const currentLabel = menuItems.find((m) => m.key === selectedKey)?.label || 'loop//agent';

  return (
    <AntLayout style={{ minHeight: '100vh' }}>
      {/* 侧边栏始终深色 surface —— 仪器面板感 */}
      <Sider
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        style={{
          background: '#0B0F14',
          borderRight: '1px solid #232C38',
        }}
      >
        <div
          className="brand-mark"
          style={{
            height: 48,
            margin: 12,
            fontSize: collapsed ? 16 : 15,
            textAlign: 'center',
            lineHeight: '48px',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            justifyContent: 'center',
          }}
        >
          <span className="brand-mark__icon">
            <LoopIcon size={collapsed ? 20 : 18} />
          </span>
          {!collapsed && (
            <span>
              loop<span className="brand-mark__slash">//</span>agent
            </span>
          )}
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selectedKey]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <AntLayout>
        <Header
          style={{
            padding: '0 24px',
            background: token.colorBgContainer,
            borderBottom: '1px solid var(--border)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            height: 48,
          }}
        >
          <span className="route-title">{currentLabel}</span>
          <Space>
            <Tooltip title={mode === 'dark' ? '切换到亮色' : '切换到暗色'}>
              <Button
                type="text"
                icon={mode === 'dark' ? <BulbFilled /> : <BulbOutlined />}
                onClick={toggle}
              />
            </Tooltip>
          </Space>
        </Header>
        <Content style={{ margin: 16 }}>
          <Outlet />
        </Content>
      </AntLayout>
    </AntLayout>
  );
}
