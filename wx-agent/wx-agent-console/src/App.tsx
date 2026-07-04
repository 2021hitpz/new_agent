// 完整路由 + Layout

import { Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout';
import ErrorBoundary from './components/ErrorBoundary';
import ChatPage from './pages/ChatPage';
import AccountsPage from './pages/AccountsPage';
import SessionsPage from './pages/SessionsPage';
import ToolsPage from './pages/ToolsPage';
import ToolServersPage from './pages/ToolServersPage';
import WorkersPage from './pages/WorkersPage';
import SkillsPage from './pages/SkillsPage';
import ConfigSyncPage from './pages/ConfigSyncPage';
import ModelsPage from './pages/ModelsPage';

export default function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Navigate to="/chat" replace />} />
          <Route path="chat" element={<ChatPage />} />
          <Route path="chat/:sessionKey" element={<ChatPage />} />
          <Route path="accounts" element={<AccountsPage />} />
          <Route path="sessions" element={<SessionsPage />} />
          <Route path="tools" element={<ToolsPage />} />
          <Route path="tool-servers" element={<ToolServersPage />} />
          <Route path="workers" element={<WorkersPage />} />
          <Route path="skills" element={<SkillsPage />} />
          <Route path="models" element={<ModelsPage />} />
          <Route path="config" element={<ConfigSyncPage />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  );
}
