import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { FileText } from 'lucide-react';
import ChatWindow from '@/components/Chat/ChatWindow.jsx';
import ErrorBanner from '@/components/Chat/ErrorBanner.jsx';
import { QuestionForm } from '@/components/common/QuestionForm.jsx';
import WorkspaceShell from '@/components/layout/WorkspaceShell.jsx';
import { useChatStore } from '@/store/chatStore.js';

const Chat = () => {
  const { conversationId: routeConversationId } = useParams();
  const navigate = useNavigate();
  const [question, setQuestion] = useState('');
  const conversationTitle = useChatStore((state) => state.conversationTitle);
  const loadedConversationId = useChatStore((state) => state.loadedConversationId);
  const messages = useChatStore((state) => state.messages);
  const loading = useChatStore((state) => state.loading);
  const loadingConversation = useChatStore((state) => state.loadingConversation);
  const error = useChatStore((state) => state.error);
  const uploadedDocument = useChatStore((state) => state.uploadedDocument);
  const conversationDocumentId = useChatStore(
    (state) => state.conversationDocumentId,
  );
  const chatMode = useChatStore((state) => state.chatMode);
  const loadHistory = useChatStore((state) => state.loadHistory);
  const sendMessage = useChatStore((state) => state.sendMessage);
  const clearChat = useChatStore((state) => state.clearChat);

  useEffect(() => {
    if (!routeConversationId) return;
    void loadHistory(routeConversationId);
  }, [loadHistory, routeConversationId]);

  useEffect(() => clearChat, [clearChat]);

  const routeConversationMatches =
    !routeConversationId || loadedConversationId === routeConversationId;
  const routeConversationLoading =
    Boolean(routeConversationId) &&
    !routeConversationMatches &&
    (!error || loadingConversation);
  const visibleMessages = routeConversationMatches ? messages : [];
  const sourceFilename =
    uploadedDocument?.documentId === conversationDocumentId
      ? uploadedDocument.originalFilename
      : null;

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!question.trim()) return;

    const id = await sendMessage(question.trim());
    if (!id) return;
    if (!routeConversationId) {
      navigate(`/chat/${id}`, { replace: true });
    }
    setQuestion('');
  };

  const handleDocumentUploaded = () => {
    navigate('/', { replace: true });
  };

  return (
    <WorkspaceShell
      pageTitle={
        routeConversationLoading
          ? 'Loading conversation'
          : conversationTitle || 'Conversation'
      }
    >
      <main className="chat-page">
        <div className="chat-page-heading">
          <div>
            <p className="section-eyebrow">AI WORKSPACE</p>
            <h1>
              {conversationTitle || 'Your conversation'}
            </h1>
          </div>
          <div className="chat-heading-indicators">
            <span className="chat-mode-badge">{{
              general: 'General AI',
              document: 'Document AI',
              hybrid: 'Hybrid AI',
            }[chatMode]}</span>
            {(conversationDocumentId || sourceFilename) && (
              <span className="chat-document-context" title={sourceFilename || 'PDF linked to this conversation'}>
                <FileText size={15} />
                <span>{sourceFilename || 'PDF linked'}</span>
              </span>
            )}
          </div>
        </div>

        {error && <ErrorBanner error={error} />}

        <div className="chat-thread-panel">
          <ChatWindow
            messages={visibleMessages}
            loading={loadingConversation || routeConversationLoading}
            sourceFilename={sourceFilename}
          />
        </div>

        <div className="chat-composer-dock">
          <QuestionForm
            question={question}
            setQuestion={setQuestion}
            onSubmit={handleSubmit}
            onDocumentUploaded={handleDocumentUploaded}
            disabled={
              loading || loadingConversation || !routeConversationMatches
            }
          />
        </div>
      </main>
    </WorkspaceShell>
  );
};

export default Chat;
