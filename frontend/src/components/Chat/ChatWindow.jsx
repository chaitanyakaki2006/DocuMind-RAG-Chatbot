import { isValidElement, memo, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import rehypeHighlight from 'rehype-highlight';
import remarkGfm from 'remark-gfm';
import {
  Check,
  ChevronDown,
  Copy,
  FileText,
  Sparkles,
  UserRound,
} from 'lucide-react';

const textFromNodes = (nodes) => {
  if (typeof nodes === 'string' || typeof nodes === 'number') return String(nodes);
  if (Array.isArray(nodes)) return nodes.map(textFromNodes).join('');
  if (nodes && typeof nodes === 'object' && 'props' in nodes) {
    return textFromNodes(nodes.props.children);
  }
  return '';
};

const CodeBlock = ({ language, className, text, children }) => {
  const [copyState, setCopyState] = useState('idle');

  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopyState('copied');
      window.setTimeout(() => setCopyState('idle'), 1800);
    } catch {
      setCopyState('error');
    }
  };

  return (
    <div className="answer-code-block">
      <div className="answer-code-toolbar">
        <span>{language || 'Code'}</span>
        <button
          type="button"
          onClick={copyCode}
          aria-label={copyState === 'error' ? 'Copy code failed' : 'Copy code'}
        >
          {copyState === 'copied' ? <Check size={13} /> : <Copy size={13} />}
          <span>
            {copyState === 'copied'
              ? 'Copied'
              : copyState === 'error'
                ? 'Copy failed'
                : 'Copy code'}
          </span>
        </button>
      </div>
      <pre>
        <code className={className || (language ? `language-${language}` : undefined)}>
          {children ?? text}
        </code>
      </pre>
    </div>
  );
};

const markdownComponents = {
  code({ className, children, ...props }) {
    return (
      <code className={className || 'answer-inline-code'} {...props}>
        {children}
      </code>
    );
  },
  pre({ children }) {
    const code = Array.isArray(children) ? children[0] : children;
    if (!isValidElement(code)) return <pre>{children}</pre>;

    const language = code.props.className?.match(/language-([\w-]+)/)?.[1];
    const highlightedChildren = code.props.children;
    const text = textFromNodes(highlightedChildren).replace(/\n$/, '');

    return (
      <CodeBlock
        language={language}
        className={code.props.className}
        text={text}
      >
        {highlightedChildren}
      </CodeBlock>
    );
  },
  table({ children }) {
    return (
      <div className="answer-table-scroll">
        <table className="answer-table">{children}</table>
      </div>
    );
  },
};

const MarkdownAnswer = ({ text }) => {
  return (
    <div className="answer-markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={markdownComponents}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
};

const TypingIndicator = () => (
  <div className="typing-indicator" role="status" aria-label="DocuMind is writing">
    <span />
    <span />
    <span />
  </div>
);

const MessageItem = memo(({ message, sourceFilename }) => {
  const [copyState, setCopyState] = useState('idle');
  const isUser = message.role === 'user';
  const sourcePages = Array.isArray(message.source_pages)
    ? [...new Set(message.source_pages)].sort((a, b) => a - b)
    : [];

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopyState('copied');
      window.setTimeout(() => setCopyState('idle'), 1800);
    } catch {
      setCopyState('error');
    }
  };

  return (
    <article className={`message-row ${isUser ? 'message-row-user' : ''}`}>
      {!isUser && (
        <span className="message-avatar assistant-avatar" aria-hidden="true">
          <Sparkles size={17} />
        </span>
      )}
      <div className={`message-content ${isUser ? 'message-content-user' : ''}`}>
        <div className="message-author">{isUser ? 'You' : 'DocuMind'}</div>
        <div className={`message-bubble ${isUser ? 'message-bubble-user' : 'message-bubble-assistant'}`}>
          {message.pending ? (
            <TypingIndicator />
          ) : isUser ? (
            <p className="user-message-text">{message.text}</p>
          ) : (
            <>
              {message.answer_source && (
                <span
                  className={`answer-source-badge answer-source-${message.answer_source}`}
                >
                  {message.answer_source === 'document'
                    ? 'From your PDF'
                    : 'General AI knowledge'}
                </span>
              )}
              <MarkdownAnswer text={message.text} />
              <div className="assistant-message-actions">
                {copyState === 'error' && (
                  <span className="copy-error" role="status">
                    Could not copy. Select the answer text to copy it.
                  </span>
                )}
                <button
                  type="button"
                  className="copy-answer-button"
                  onClick={handleCopy}
                  aria-label={copyState === 'copied' ? 'Answer copied' : 'Copy answer'}
                >
                  {copyState === 'copied' ? <Check size={14} /> : <Copy size={14} />}
                  <span>{copyState === 'copied' ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
              {sourcePages.length > 0 && (
                <details className="message-sources">
                  <summary className="message-sources-heading">
                    <FileText size={15} />
                    <span>Sources</span>
                    {sourceFilename && (
                      <span className="source-document-name" title={sourceFilename}>
                        {sourceFilename}
                      </span>
                    )}
                    <ChevronDown className="source-expand-icon" size={14} />
                  </summary>
                  <div className="source-page-list">
                    {sourcePages.map((page) => (
                      <span className="source-page-badge" key={page}>
                        Page {page}
                      </span>
                    ))}
                  </div>
                </details>
              )}
            </>
          )}
        </div>
      </div>
      {isUser && (
        <span className="message-avatar user-avatar" aria-hidden="true">
          <UserRound size={17} />
        </span>
      )}
    </article>
  );
});

const ChatWindow = ({
  messages,
  loading = false,
  sourceFilename = null,
}) => {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages]);

  if (loading) {
    return (
      <div className="chat-empty-state chat-history-loading" role="status">
        <span className="chat-empty-icon">
          <Sparkles size={21} />
        </span>
        <h2>Loading conversation</h2>
        <div className="chat-message-skeleton" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      </div>
    );
  }

  if (messages.length === 0) {
    return (
      <div className="chat-empty-state">
        <span className="chat-empty-icon">
          <Sparkles size={21} />
        </span>
        <h2>Ready when you are</h2>
        <p>Ask a question below. Choose General AI to explore without a PDF, or select a document-aware mode.</p>
      </div>
    );
  }

  return (
    <div className="chat-message-list" role="log" aria-live="polite">
      {messages.map((message) => (
        <MessageItem
          key={message.id}
          message={message}
          sourceFilename={sourceFilename}
        />
      ))}
      <div ref={bottomRef} />
    </div>
  );
};

export default ChatWindow;
