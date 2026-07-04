// CodeBlock —— 代码块高亮 + 复制

import { Button, Tooltip, message } from 'antd';
import { CopyOutlined } from '@ant-design/icons';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneLight } from 'react-syntax-highlighter/dist/esm/styles/prism';

interface CodeBlockProps {
  language: string;
  code: string;
}

// 语言别名映射
const LANG_MAP: Record<string, string> = {
  ts: 'typescript',
  tsx: 'tsx',
  js: 'javascript',
  jsx: 'jsx',
  py: 'python',
  sh: 'bash',
  shell: 'bash',
  yml: 'yaml',
  md: 'markdown',
  '': 'text',
};

export default function CodeBlock({ language, code }: CodeBlockProps) {
  const lang = LANG_MAP[language.toLowerCase()] || language || 'text';

  const handleCopy = () => {
    navigator.clipboard.writeText(code).then(() => {
      message.success('已复制');
    });
  };

  return (
    <div style={{ position: 'relative', margin: '8px 0', borderRadius: 6, overflow: 'hidden' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '4px 12px',
          background: '#f0f0f0',
          fontSize: 12,
          color: '#666',
        }}
      >
        <span>{lang}</span>
        <Tooltip title="复制代码">
          <Button
            size="small"
            type="text"
            icon={<CopyOutlined />}
            onClick={handleCopy}
          />
        </Tooltip>
      </div>
      <SyntaxHighlighter
        language={lang}
        style={oneLight}
        customStyle={{
          margin: 0,
          borderRadius: 0,
          fontSize: 13,
          maxHeight: 500,
        }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  );
}
