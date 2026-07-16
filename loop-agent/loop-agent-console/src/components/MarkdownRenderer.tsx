// MarkdownRenderer —— Markdown 渲染（支持 GFM + 代码高亮）

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import CodeBlock from './CodeBlock';

interface MarkdownRendererProps {
  content: string;
}

export default function MarkdownRenderer({ content }: MarkdownRendererProps) {
  return (
    <div className="markdown-body" style={{ lineHeight: 1.7, fontSize: 14 }}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          code({ className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || '');
            const code = String(children).replace(/\n$/, '');
            // 行内代码（无 language- 前缀且无换行）
            if (!match && !code.includes('\n')) {
              return (
                <code
                  style={{
                    background: 'var(--elevated)',
                    border: '1px solid var(--border)',
                    padding: '2px 6px',
                    borderRadius: 3,
                    fontSize: 13,
                  }}
                  {...props}
                >
                  {children}
                </code>
              );
            }
            return <CodeBlock language={match?.[1] || 'text'} code={code} />;
          },
          // 表格样式
          table({ children }) {
            return (
              <table
                style={{
                  borderCollapse: 'collapse',
                  width: '100%',
                  margin: '8px 0',
                  fontSize: 13,
                }}
              >
                {children}
              </table>
            );
          },
          th({ children }) {
            return (
              <th style={{ border: '1px solid var(--border)', padding: '6px 12px', background: 'var(--elevated)', textAlign: 'left' }}>
                {children}
              </th>
            );
          },
          td({ children }) {
            return <td style={{ border: '1px solid var(--border)', padding: '6px 12px' }}>{children}</td>;
          },
          // 链接新窗口打开
          a({ href, children }) {
            return (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            );
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
