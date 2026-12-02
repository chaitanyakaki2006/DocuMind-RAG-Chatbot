import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowUpRight,
  BookOpenText,
  Code2,
  FileText,
  Sparkles,
} from 'lucide-react';
import { QuestionForm } from '@/components/common/QuestionForm.jsx';
import DocumentDropzone from '@/components/Home/DocumentDropzone.jsx';
import ErrorBanner from '@/components/Chat/ErrorBanner.jsx';
import WorkspaceShell from '@/components/layout/WorkspaceShell.jsx';
import { useChatStore } from '@/store/chatStore.js';

const modes = [
  {
    id: 'general',
    title: 'General AI',
    description: 'Explore ideas, learn concepts and solve problems.',
    icon: Sparkles,
  },
  {
    id: 'document',
    title: 'Document AI',
    description: 'Ask questions and discover insights from your PDFs.',
    icon: FileText,
  },
  {
    id: 'hybrid',
    title: 'Hybrid AI',
    description: 'Combine document knowledge with general AI intelligence.',
    icon: BookOpenText,
  },
];

const suggestedPrompts = [
  { text: 'Explain a programming concept.', mode: 'general', icon: Code2 },
  {
    text: 'Summarize my uploaded document.',
    mode: 'document',
    icon: FileText,
  },
  {
    text: 'Help me understand an AI topic.',
    mode: 'hybrid',
    icon: Sparkles,
  },
  {
    text: 'Write and explain a Python program.',
    mode: 'general',
    icon: Code2,
  },
];

const Home = () => {
  const [question, setQuestion] = useState('');
  const navigate = useNavigate();
  const uploadedDocument = useChatStore((state) => state.uploadedDocument);
  const chatMode = useChatStore((state) => state.chatMode);
  const setChatMode = useChatStore((state) => state.setChatMode);
  const sendMessage = useChatStore((state) => state.sendMessage);
  const clearChat = useChatStore((state) => state.clearChat);
  const loading = useChatStore((state) => state.loading);
  const error = useChatStore((state) => state.error);

  useEffect(() => {
    clearChat();
  }, [clearChat]);

  const askQuestion = useCallback(
    async (text) => {
      if (!text.trim() || loading) return;
      if (chatMode === 'document' && !uploadedDocument?.documentId) return;
      const conversationId = await sendMessage(text.trim());
      if (conversationId) {
        navigate(`/chat/${conversationId}`);
      }
    },
    [chatMode, loading, navigate, sendMessage, uploadedDocument]
  );

  const handleSubmit = useCallback(
    (event) => {
      event.preventDefault();
      askQuestion(question);
    },
    [askQuestion, question]
  );

  const selectPrompt = (prompt, mode) => {
    setChatMode(mode);
    setQuestion(prompt);
    window.requestAnimationFrame(() => {
      if (mode === 'document' && !uploadedDocument?.documentId) {
        document.querySelector('.document-upload-section')?.scrollIntoView({
          behavior: 'smooth',
          block: 'center',
        });
        return;
      }

      const input = document.querySelector('.home-question-form .composer-input');
      input?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      input?.focus({ preventScroll: true });
    });
  };

  return (
    <WorkspaceShell pageTitle="New conversation">
      <main className="home-page">
        <div className="home-page-inner">
          <section className="welcome-hero welcome-hero-centered">
            <div className="welcome-copy welcome-copy-centered">
              <div className="welcome-eyebrow">
                <Sparkles size={15} />
                <span>YOUR AI WORKSPACE</span>
              </div>
              <h1>
                Hello, what would you like to explore?
              </h1>
              <p>
                Your documents, ideas and questions — one intelligent conversation.
              </p>
            </div>
          </section>

          {error && <ErrorBanner error={error} />}

          <section className="mode-selection-section" aria-label="Choose an AI mode">
            <div className="mode-card-grid">
              {modes.map(({ id, title, description, icon: Icon }) => (
                <button
                  type="button"
                  className={`mode-card ${chatMode === id ? 'mode-card-selected' : ''}`}
                  key={id}
                  onClick={() => setChatMode(id)}
                  aria-pressed={chatMode === id}
                >
                  <span className={`mode-card-icon mode-card-icon-${id}`}>
                    <Icon size={19} />
                  </span>
                  <span className="mode-card-copy">
                    <span className="mode-card-title">{title}</span>
                    <span className="mode-card-description">{description}</span>
                  </span>
                  <span className="mode-card-indicator" aria-hidden="true" />
                </button>
              ))}
            </div>
          </section>

          <section className="suggested-prompts-section" aria-label="Suggested prompts">
            <div className="section-heading-row">
              <div>
                <p className="section-eyebrow">A LITTLE INSPIRATION</p>
                <h2>Try asking</h2>
              </div>
            </div>
            <div className="suggested-question-grid">
              {suggestedPrompts.map(({ text, mode, icon: Icon }) => (
                <button
                  type="button"
                  className="suggested-question"
                  key={text}
                  onClick={() => selectPrompt(text, mode)}
                  disabled={loading}
                >
                  <span className="suggested-prompt-icon"><Icon size={16} /></span>
                  <span>{text}</span>
                  <ArrowUpRight size={16} />
                </button>
              ))}
            </div>
          </section>

          <DocumentDropzone />

          <div className="home-question-form">
            <QuestionForm
              question={question}
              setQuestion={setQuestion}
              onSubmit={handleSubmit}
              disabled={loading}
            />
          </div>

          {!uploadedDocument && (
            <p className="upload-footnote">
              General AI works without a PDF. Upload one to ground Document AI
              and Hybrid AI in your file.
            </p>
          )}
        </div>
      </main>
    </WorkspaceShell>
  );
};

export default Home;
