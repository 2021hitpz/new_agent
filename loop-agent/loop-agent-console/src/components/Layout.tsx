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

export default function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { token } = theme.useToken();
  const { mode, toggle } = useThemeStore();

  // 当前选中的菜单项（取第一级路径）
  const selectedKey = '/' + location.pathname.split('/')[1];

  return (
    <AntLayout style={{ minHeight: '100vh' }}>
      <Sider collapsible collapsed={collapsed} onCollapse={setCollapsed}>
        <div
          style={{
            height: 48,
            margin: 12,
            color: '#fff',
            fontSize: collapsed ? 14 : 16,
            fontWeight: 600,
            textAlign: 'center',
            lineHeight: '48px',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
          }}
        >
          {collapsed ? 'LA' : 'LoopAgent 控制台'}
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
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <span style={{ fontSize: 16, fontWeight: 500 }}>
            {menuItems.find((m) => m.key === selectedKey)?.label || 'LoopAgent'}
          </span>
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
