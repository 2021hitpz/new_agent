// MessageInput —— 底部输入框
// 支持图片粘贴 / 拖拽 / 上传按钮（base64 data URI 直传）
// 支持选择 Skill 指定执行

import { useRef, useState, useEffect } from 'react';
import { Input, Button, Space, Select } from 'antd';
import { SendOutlined, PaperClipOutlined, CloseOutlined, ThunderboltOutlined } from '@ant-design/icons';
import type { ImageAttachment } from '../../types/session';
import { SkillAPI } from '../../api/skill-manager';
import type { SkillSummary } from '../../api/skill-manager';

interface MessageInputProps {
  onSend: (content: string, images: ImageAttachment[]) => void;
  disabled: boolean;
  placeholder?: string;
}

// File → ImageAttachment（base64 data URI）
function fileToAttachment(file: File): Promise<ImageAttachment> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve({
        type: 'image',
        id: `img_${crypto.randomUUID().replace(/-/g, '').slice(0, 8)}`,
        name: file.name,
        data: reader.result as string,
        mime_type: file.type || null,
      });
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

export default function MessageInput({ onSend, disabled, placeholder }: MessageInputProps) {
  const [value, setValue] = useState('');
  const [images, setImages] = useState<ImageAttachment[]>([]);
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [selectedSkill, setSelectedSkill] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // 加载 skill 列表
  useEffect(() => {
    SkillAPI.list()
      .then(setSkills)
      .catch(() => {});
  }, []);

  const addFiles = async (files: File[]) => {
    const imageFiles = files.filter((f) => f.type.startsWith('image/'));
    if (imageFiles.length === 0) return;
    const atts = await Promise.all(imageFiles.map(fileToAttachment));
    setImages((prev) => [...prev, ...atts]);
  };

  const removeImage = (idx: number) => {
    setImages((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSend = () => {
    const trimmed = value.trim();
    if (disabled) return;
    if (!trimmed && images.length === 0) return;
    // 如果选了 skill，在消息前加上指令让 LLM 调用 skill 工具
    let content = trimmed;
    if (selectedSkill) {
      content = `请先调用 skill 工具，传入 skill_name="${selectedSkill}"，然后严格按照该 skill 的 SOP 处理以下请求：\n\n${trimmed}`;
    }
    onSend(content, images);
    setValue('');
    setImages([]);
    setSelectedSkill(null);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    // Enter 发送，Shift+Enter 换行
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    const files: File[] = [];
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      if (item.kind === 'file' && item.type.startsWith('image/')) {
        const f = item.getAsFile();
        if (f) files.push(f);
      }
    }
    if (files.length > 0) {
      e.preventDefault(); // 防止图片被当文本插入
      addFiles(files);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (disabled) return;
    const files = Array.from(e.dataTransfer?.files || []);
    if (files.length > 0) addFiles(files);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
  };

  const triggerFileInput = () => {
    if (!disabled) fileInputRef.current?.click();
  };

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length > 0) addFiles(files);
    e.target.value = ''; // 允许重复选同一文件
  };

  const canSend = !disabled && (value.trim().length > 0 || images.length > 0);

  return (
    <div
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      style={{
        padding: '12px 16px',
        background: 'var(--surface)',
        borderTop: '1px solid var(--border)',
      }}
    >
      {/* Skill 选择栏 */}
      {skills.length > 0 && (
        <div style={{ marginBottom: 8 }}>
          <Select
            size="small"
            allowClear
            placeholder={
              <span>
                <ThunderboltOutlined style={{ marginRight: 4 }} />
                选择 Skill（可选）
              </span>
            }
            value={selectedSkill ?? undefined}
            onChange={(v) => setSelectedSkill(v ?? null)}
            disabled={disabled}
            style={{ minWidth: 200 }}
            options={skills.map((s) => ({
              value: s.name,
              label: (
                <span>
                  <span style={{ fontWeight: 500 }}>{s.name}</span>
                  <span style={{ marginLeft: 8, fontSize: 12, color: 'var(--text-muted)' }}>
                    {s.description}
                  </span>
                </span>
              ),
            }))}
            optionFilterProp="value"
          />
        </div>
      )}

      {images.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
          {images.map((img, i) => (
            <div key={img.id || i} style={{ position: 'relative' }}>
              <img
                src={img.data}
                alt={`${img.id || `image-${i + 1}`}: ${img.name}`}
                style={{ height: 60, borderRadius: 4, display: 'block' }}
              />
              <span
                style={{
                  position: 'absolute',
                  left: 4,
                  bottom: 4,
                  padding: '1px 5px',
                  borderRadius: 3,
                  background: 'rgba(0, 0, 0, 0.72)',
                  color: '#fff',
                  fontSize: 10,
                  maxWidth: 100,
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {(img.id ? img.id.slice(0, 12) : `image-${i + 1}`) + ` · #${i + 1}`}
              </span>
              <Button
                size="small"
                shape="circle"
                icon={<CloseOutlined />}
                onClick={() => removeImage(i)}
                style={{ position: 'absolute', top: -8, right: -8, padding: 0, minWidth: 20 }}
              />
            </div>
          ))}
        </div>
      )}
      <Space.Compact style={{ width: '100%' }}>
        <Button
          icon={<PaperClipOutlined />}
          onClick={triggerFileInput}
          disabled={disabled}
          style={{ height: 'auto', borderRadius: '6px 0 0 6px' }}
        />
        <Input.TextArea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          onPaste={handlePaste}
          placeholder={
            placeholder ||
            (disabled ? 'Agent 运行中...' : '输入消息（Enter 发送，Shift+Enter 换行，可粘贴/拖入图片）')
          }
          disabled={disabled}
          autoSize={{ minRows: 1, maxRows: 6 }}
          style={{ borderRadius: 0 }}
        />
        <Button
          type="primary"
          icon={<SendOutlined />}
          onClick={handleSend}
          disabled={!canSend}
          style={{ height: 'auto', borderRadius: '0 6px 6px 0' }}
        >
          发送
        </Button>
      </Space.Compact>
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        multiple
        onChange={onFileChange}
        style={{ display: 'none' }}
      />
    </div>
  );
}
