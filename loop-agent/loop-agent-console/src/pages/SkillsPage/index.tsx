// SkillsPage — Skill 列表 + SKILL.md 查看 + 安装 + 上传

import { useEffect, useState } from 'react';
import {
  Card,
  List,
  Button,
  Space,
  Drawer,
  Modal,
  Form,
  Input,
  Select,
  Upload,
  message,
  Spin,
} from 'antd';
import {
  ReloadOutlined,
  EyeOutlined,
  DownloadOutlined,
  UploadOutlined,
  InboxOutlined,
} from '@ant-design/icons';
import { useSkillStore } from '../../stores/skillStore';
import { useSessionStore } from '../../stores/sessionStore';
import MarkdownRenderer from '../../components/MarkdownRenderer';

export default function SkillsPage() {
  const { skills, currentContent, loading, fetchSkills, fetchSkill, installSkill, uploadSkill } =
    useSkillStore();
  const { sessions, fetchSessions } = useSessionStore();
  const [detailDrawerOpen, setDetailDrawerOpen] = useState(false);
  const [installModalOpen, setInstallModalOpen] = useState(false);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [selectedSkill, setSelectedSkill] = useState<string | null>(null);
  const [installForm] = Form.useForm();

  useEffect(() => {
    fetchSkills();
    fetchSessions();
  }, [fetchSkills, fetchSessions]);

  const handleView = async (name: string) => {
    setSelectedSkill(name);
    await fetchSkill(name);
    setDetailDrawerOpen(true);
  };

  const handleInstall = async () => {
    const values = await installForm.validateFields();
    const result = await installSkill(values.session_key, values.skill_name);
    if (result.ok) {
      message.success(`Skill 安装成功`);
    } else {
      message.error(`安装失败: ${result.error}`);
    }
    setInstallModalOpen(false);
    installForm.resetFields();
  };

  const handleUpload = async (file: File) => {
    setUploading(true);
    const result = await uploadSkill(file);
    setUploading(false);
    if (result.ok) {
      message.success(`Skill "${result.name}" 上传成功`);
      setUploadModalOpen(false);
    } else {
      message.error(`上传失败: ${result.error}`);
    }
  };

  return (
    <Card
      title="Skill 管理"
      extra={
        <Space>
          <Button icon={<UploadOutlined />} onClick={() => setUploadModalOpen(true)}>
            上传 Skill
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => fetchSkills()}>
            刷新
          </Button>
        </Space>
      }
    >
      <List
        loading={loading}
        dataSource={skills}
        renderItem={(skill) => (
          <List.Item
            actions={[
              <Button
                type="link"
                icon={<EyeOutlined />}
                onClick={() => handleView(skill.name)}
              >
                查看
              </Button>,
              <Button
                type="link"
                icon={<DownloadOutlined />}
                onClick={() => {
                  setSelectedSkill(skill.name);
                  installForm.setFieldsValue({ skill_name: skill.name });
                  setInstallModalOpen(true);
                }}
              >
                安装
              </Button>,
            ]}
          >
            <List.Item.Meta
              title={
                <Space>
                  <strong>{skill.name}</strong>
                </Space>
              }
              description={
                <div>
                  <p style={{ marginBottom: 4 }}>{skill.description}</p>
                  <code style={{ fontSize: 11, color: 'var(--text-muted)' }}>{skill.path}</code>
                  <p
                    style={{
                      marginTop: 4,
                      fontSize: 12,
                      color: 'var(--text-muted)',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {skill.content_preview}
                  </p>
                </div>
              }
            />
          </List.Item>
        )}
        locale={{ emptyText: '暂无 Skill' }}
      />

      {/* Skill 详情 Drawer */}
      <Drawer
        title={`Skill: ${selectedSkill}`}
        open={detailDrawerOpen}
        onClose={() => setDetailDrawerOpen(false)}
        width={720}
      >
        {loading ? (
          <div style={{ textAlign: 'center', padding: 48 }}>
            <Spin />
          </div>
        ) : currentContent ? (
          <div>
            <p style={{ color: 'var(--text-muted)' }}>{currentContent.description}</p>
            <MarkdownRenderer content={currentContent.content} />
          </div>
        ) : (
          <p>无内容</p>
        )}
      </Drawer>

      {/* 上传 Skill Modal */}
      <Modal
        title="上传 Skill"
        open={uploadModalOpen}
        footer={null}
        onCancel={() => setUploadModalOpen(false)}
      >
        <Upload.Dragger
          accept=".zip"
          multiple={false}
          maxCount={1}
          showUploadList={false}
          disabled={uploading}
          beforeUpload={(file) => {
            handleUpload(file);
            return false; // 阻止 antd 默认上传行为
          }}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">点击或拖拽 .zip 文件到此处上传</p>
          <p className="ant-upload-hint">
            压缩包内应包含 SKILL.md；支持 {`{name}/SKILL.md`} 结构或直接 SKILL.md
          </p>
        </Upload.Dragger>
        {uploading && (
          <div style={{ textAlign: 'center', marginTop: 16 }}>
            <Spin /> <span style={{ marginLeft: 8 }}>上传中...</span>
          </div>
        )}
      </Modal>

      {/* 安装 Skill Modal */}
      <Modal
        title="安装 Skill"
        open={installModalOpen}
        onOk={handleInstall}
        onCancel={() => {
          setInstallModalOpen(false);
          installForm.resetFields();
        }}
      >
        <Form form={installForm} layout="vertical">
          <Form.Item name="skill_name" label="Skill 名称" rules={[{ required: true }]}>
            <Input disabled />
          </Form.Item>
          <Form.Item name="session_key" label="目标 Session" rules={[{ required: true }]}>
            <Select
              placeholder="选择 Session"
              showSearch
              optionFilterProp="label"
              options={sessions.map((s) => ({
                label: s.key,
                value: s.key,
              }))}
            />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
