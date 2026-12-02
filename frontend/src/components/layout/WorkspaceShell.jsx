import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Check,
  Clock3,
  FileText,
  Menu,
  MessageSquarePlus,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Search,
  Settings2,
  Sparkles,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { useChatStore } from '@/store/chatStore.js';
import SettingsDialog from '@/components/layout/SettingsDialog.jsx';

const historyGroups = [
  { key: 'today', label: 'Today' },
  { key: 'yesterday', label: 'Yesterday' },
  { key: 'week', label: 'Previous 7 days' },
  { key: 'older', label: 'Older' },
];

const groupConversations = (conversations) => {
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday);
  startOfYesterday.setDate(startOfYesterday.getDate() - 1);
  const startOfWeek = new Date(startOfToday);
  startOfWeek.setDate(startOfWeek.getDate() - 7);
  const grouped = Object.fromEntries(historyGroups.map(({ key }) => [key, []]));

  conversations.forEach((conversation) => {
    const updatedAt = new Date(conversation.updated_at);
    if (Number.isNaN(updatedAt.getTime()) || updatedAt < startOfWeek) {
      grouped.older.push(conversation);
    } else if (updatedAt >= startOfToday) {
      grouped.today.push(conversation);
    } else if (updatedAt >= startOfYesterday) {
      grouped.yesterday.push(conversation);
    } else {
      grouped.week.push(conversation);
    }
  });

  return grouped;
};

const formatUpdatedAt = (value) => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
};

const readPreference = (key, fallback, allowedValues) => {
  try {
    const preference = window.localStorage.getItem(key);
    return allowedValues.includes(preference) ? preference : fallback;
  } catch {
    return fallback;
  }
};

const formatFileSize = (bytes) => {
  if (!Number.isFinite(bytes) || bytes < 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB'];
  let size = bytes / 1024;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${size.toFixed(size >= 10 ? 0 : 1)} ${units[unitIndex]}`;
};

const WorkspaceShell = ({ children, pageTitle }) => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [historyExpanded, setHistoryExpanded] = useState(true);
  const [searchText, setSearchText] = useState('');
  const [openMenuId, setOpenMenuId] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [editingTitle, setEditingTitle] = useState('');
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsError, setSettingsError] = useState('');
  const [theme, setTheme] = useState(() =>
    readPreference('documind-theme', 'dark', ['dark', 'light'])
  );
  const [density, setDensity] = useState(() =>
    readPreference('documind-chat-density', 'comfortable', ['comfortable', 'compact'])
  );
  const documentInputRef = useRef(null);
  const isCollapsed = collapsed && !mobileOpen;
  const navigate = useNavigate();
  const { conversationId: routeConversationId } = useParams();
  const loadedConversationId = useChatStore(
    (state) => state.loadedConversationId
  );
  const loadingConversation = useChatStore(
    (state) => state.loadingConversation
  );
  const conversationDocumentId = useChatStore(
    (state) => state.conversationDocumentId
  );
  const uploadedDocument = useChatStore((state) => state.uploadedDocument);
  const uploadingDocument = useChatStore((state) => state.uploadingDocument);
  const conversations = useChatStore((state) => state.conversations);
  const conversationsLoading = useChatStore((state) => state.conversationsLoading);
  const conversationsLoaded = useChatStore((state) => state.conversationsLoaded);
  const historyError = useChatStore((state) => state.historyError);
  const fetchConversations = useChatStore((state) => state.fetchConversations);
  const createConversation = useChatStore((state) => state.createConversation);
  const loadConversation = useChatStore((state) => state.loadConversation);
  const renameConversation = useChatStore((state) => state.renameConversation);
  const deleteConversation = useChatStore((state) => state.deleteConversation);
  const uploadDocument = useChatStore((state) => state.uploadDocument);
  const uploadError = useChatStore((state) => state.uploadError);

  const selectedDocument =
    uploadedDocument &&
    (!conversationDocumentId ||
      uploadedDocument.documentId === conversationDocumentId)
      ? uploadedDocument
      : null;

  useEffect(() => {
    if (!conversationsLoaded && !conversationsLoading) fetchConversations();
  }, [conversationsLoaded, conversationsLoading, fetchConversations]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      fetchConversations(searchText.trim());
    }, searchText ? 250 : 0);
    return () => window.clearTimeout(timer);
  }, [fetchConversations, searchText]);

  useEffect(() => {
    if (!settingsOpen) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') setSettingsOpen(false);
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [settingsOpen]);

  const groupedConversations = useMemo(
    () => groupConversations(conversations),
    [conversations]
  );

  const startNewChat = async () => {
    const conversation = await createConversation({
      documentId: uploadedDocument?.documentId || conversationDocumentId,
    });
    if (!conversation) return;
    navigate(`/chat/${conversation.id}`);
    setMobileOpen(false);
    setOpenMenuId(null);
  };

  const savePreference = (key, value, setter) => {
    try {
      window.localStorage.setItem(key, value);
      setter(value);
      setSettingsError('');
    } catch {
      setSettingsError('Could not save this preference in your browser.');
    }
  };

  const handleSidebarUpload = async (event) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    const document = await uploadDocument(file);
    input.value = '';
    if (document) {
      navigate('/');
      setMobileOpen(false);
    }
  };

  const openConversation = (id) => {
    if (routeConversationId === id) {
      if (loadedConversationId !== id && !loadingConversation) {
        void loadConversation(id);
      }
    } else {
      navigate(`/chat/${id}`);
    }
    setMobileOpen(false);
    setOpenMenuId(null);
  };

  const beginRename = (conversation) => {
    setEditingId(conversation.id);
    setEditingTitle(conversation.title);
    setOpenMenuId(null);
  };

  const saveRename = async (event, id) => {
    event.preventDefault();
    const title = editingTitle.trim();
    if (!title) return;
    const renamed = await renameConversation(id, title);
    if (renamed) setEditingId(null);
  };

  const confirmDelete = async (conversation) => {
    setOpenMenuId(null);
    const confirmed = window.confirm(
      `Delete "${conversation.title}" and its messages? The uploaded PDF and indexed document will not be deleted.`
    );
    if (!confirmed) return;

    const isSelected = routeConversationId === conversation.id;
    const documentId =
      uploadedDocument?.documentId || conversationDocumentId || null;
    if (isSelected) navigate('/', { replace: true });
    const deleted = await deleteConversation(conversation.id);
    if (!deleted) {
      if (isSelected) navigate(`/chat/${conversation.id}`, { replace: true });
      return;
    }

    if (isSelected) {
      const newConversation = await createConversation({
        documentId,
      });
      if (newConversation) navigate(`/chat/${newConversation.id}`);
      else navigate('/');
    }
  };

  const renderConversation = (conversation) => (
    <div
      className={`sidebar-conversation ${
        conversation.id === routeConversationId
          ? 'sidebar-conversation-active'
          : ''
      }`}
      key={conversation.id}
    >
      {editingId === conversation.id ? (
        <form
          className="sidebar-rename-form"
          onSubmit={(event) => saveRename(event, conversation.id)}
        >
          <input
            aria-label="Conversation title"
            autoFocus
            maxLength={200}
            value={editingTitle}
            onChange={(event) => setEditingTitle(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Escape') setEditingId(null);
            }}
          />
          <button type="submit" aria-label="Save conversation title">
            <Check size={14} />
          </button>
          <button
            type="button"
            aria-label="Cancel renaming"
            onClick={() => setEditingId(null)}
          >
            <X size={14} />
          </button>
        </form>
      ) : (
        <>
          <button
            type="button"
            className="sidebar-conversation-open"
            onClick={() => openConversation(conversation.id)}
            aria-current={conversation.id === routeConversationId ? 'page' : undefined}
            title={conversation.title}
          >
            <span className="sidebar-conversation-title">{conversation.title}</span>
            <span className="sidebar-conversation-time">
              {formatUpdatedAt(conversation.updated_at)}
            </span>
          </button>
          <div className="sidebar-conversation-actions">
            <button
              type="button"
              className="sidebar-history-menu-trigger"
              aria-label={`Conversation options for ${conversation.title}`}
              aria-expanded={openMenuId === conversation.id}
              onClick={() =>
                setOpenMenuId((current) =>
                  current === conversation.id ? null : conversation.id
                )
              }
            >
              <MoreHorizontal size={17} />
            </button>
            {openMenuId === conversation.id && (
              <div className="sidebar-history-menu">
                <button type="button" onClick={() => beginRename(conversation)}>
                  <Pencil size={14} />
                  <span>Rename</span>
                </button>
                <button
                  type="button"
                  className="sidebar-history-delete"
                  onClick={() => confirmDelete(conversation)}
                >
                  <Trash2 size={14} />
                  <span>Delete</span>
                </button>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );

  return (
    <div
      className="workspace-shell"
      data-theme={theme}
      data-density={density}
    >
      {mobileOpen && (
        <button
          type="button"
          className="sidebar-backdrop md:hidden"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`workspace-sidebar ${
          isCollapsed ? 'workspace-sidebar-collapsed' : ''
        } ${mobileOpen ? 'workspace-sidebar-mobile-open' : ''}`}
        aria-label="Main navigation"
      >
        <div className="sidebar-brand-row">
          <button
            type="button"
            className="sidebar-brand"
            onClick={() => {
              navigate('/');
              setMobileOpen(false);
            }}
            aria-label="DocuMind home"
          >
            <span className="brand-mark">
              <Sparkles size={19} strokeWidth={2.2} />
            </span>
            {!isCollapsed && (
              <span className="brand-wordmark">
                Docu<span>Mind</span>
              </span>
            )}
          </button>
          <button
            type="button"
            className="sidebar-icon-button hidden md:inline-flex"
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
          <button
            type="button"
            className="sidebar-icon-button md:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <button
          type="button"
          className={`new-chat-button ${
            isCollapsed ? 'new-chat-button-collapsed' : ''
          }`}
          onClick={startNewChat}
          title={isCollapsed ? 'New chat' : undefined}
        >
          <MessageSquarePlus size={18} />
          {!isCollapsed && <span>New chat</span>}
        </button>

        <section className="sidebar-history">
          <button
            type="button"
            className={`sidebar-history-heading ${
              isCollapsed ? 'sidebar-history-heading-collapsed' : ''
            }`}
            onClick={() => {
              if (isCollapsed) setCollapsed(false);
              else setHistoryExpanded((expanded) => !expanded);
            }}
            aria-expanded={isCollapsed ? undefined : historyExpanded}
            title={isCollapsed ? 'Conversation history' : undefined}
          >
            <Clock3 size={16} />
            {!isCollapsed && (
              <>
                <span>History</span>
                <span className="sidebar-history-count">{conversations.length}</span>
              </>
            )}
          </button>

          {!isCollapsed && historyExpanded && (
            <>
              <label className="sidebar-history-search">
                <Search size={15} />
                <input
                  type="search"
                  aria-label="Search conversations"
                  placeholder="Search conversations"
                  value={searchText}
                  onChange={(event) => setSearchText(event.target.value)}
                />
                {searchText && (
                  <button
                    type="button"
                    aria-label="Clear conversation search"
                    onClick={() => setSearchText('')}
                  >
                    <X size={14} />
                  </button>
                )}
              </label>

              {historyError && (
                <div className="sidebar-history-error" role="alert">
                  <span>{historyError}</span>
                  <button type="button" onClick={() => fetchConversations(searchText)}>
                    Retry
                  </button>
                </div>
              )}

              <div className="sidebar-history-list">
                {conversationsLoading && !conversationsLoaded ? (
                  <div className="sidebar-history-skeleton" aria-label="Loading history">
                    {[0, 1, 2].map((item) => (
                      <div className="history-skeleton-item" key={item}>
                        <span />
                        <span />
                      </div>
                    ))}
                  </div>
                ) : conversations.length === 0 ? (
                  <p className="sidebar-history-empty">
                    {searchText.trim()
                      ? 'No conversations match your search.'
                      : 'No conversations yet'}
                  </p>
                ) : (
                  historyGroups.map(({ key, label }) => {
                    const items = groupedConversations[key];
                    if (items.length === 0) return null;
                    return (
                      <div className="sidebar-history-group" key={key}>
                        <p className="sidebar-history-group-title">{label}</p>
                        {items.map(renderConversation)}
                      </div>
                    );
                  })
                )}
              </div>
            </>
          )}
        </section>

        {!isCollapsed && (
          <div className="sidebar-utility">
            <section className="sidebar-document-panel" aria-label="Uploaded documents">
              <div className="sidebar-document-panel-heading">
                <span>UPLOADED DOCUMENTS</span>
                <button
                  type="button"
                  className="sidebar-upload-button"
                  onClick={() => documentInputRef.current?.click()}
                  disabled={uploadingDocument}
                  aria-label={selectedDocument ? 'Upload another PDF' : 'Upload a PDF'}
                  title={selectedDocument ? 'Upload another PDF' : 'Upload a PDF'}
                >
                  {uploadingDocument ? (
                    <span className="sidebar-spinner" aria-hidden="true" />
                  ) : (
                    <UploadCloud size={16} />
                  )}
                </button>
                <input
                  ref={documentInputRef}
                  className="visually-hidden-input"
                  type="file"
                  accept=".pdf,application/pdf"
                  onChange={handleSidebarUpload}
                  disabled={uploadingDocument}
                  aria-label="Choose a PDF to upload"
                />
              </div>
              <div className="sidebar-document">
                <span className="sidebar-document-icon">
                  <FileText size={17} />
                </span>
                <span className="sidebar-document-copy">
                  <span className="sidebar-document-name" title={selectedDocument?.originalFilename}>
                    {uploadingDocument
                      ? 'Processing PDF…'
                      : selectedDocument?.originalFilename ||
                        (conversationDocumentId
                          ? 'PDF linked to this conversation'
                          : 'No document uploaded')}
                  </span>
                  <span className="sidebar-document-status">
                    {uploadingDocument
                      ? 'Uploading and indexing'
                      : selectedDocument
                        ? [
                            'Ready',
                            formatFileSize(selectedDocument.sizeBytes),
                            `${selectedDocument.insertedCount} chunks indexed`,
                          ]
                            .filter(Boolean)
                            .join(' · ')
                        : conversationDocumentId
                          ? 'Document association saved'
                          : 'Upload a PDF to get started'}
                  </span>
                </span>
              </div>
              {uploadError && (
                <p className="sidebar-upload-error" role="alert">{uploadError}</p>
              )}
            </section>

            <button
              type="button"
              className="sidebar-utility-button"
              onClick={() => {
                setSettingsError('');
                setSettingsOpen(true);
              }}
            >
              <Settings2 size={16} />
              <span>Settings</span>
            </button>
            <div className="sidebar-theme-note">
              <span className="sidebar-theme-dot" />
              <span>{theme === 'dark' ? 'Dark workspace' : 'Light workspace'}</span>
            </div>
            <div className="sidebar-footer">
              <span className="sidebar-footer-mark">
                <Sparkles size={14} />
              </span>
              <span>Ask with confidence. Cite your source.</span>
            </div>
          </div>
        )}
      </aside>

      <div className="workspace-main">
        <header className="workspace-topbar">
          <button
            type="button"
            className="mobile-menu-button md:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={20} />
          </button>
          <div className="topbar-title">
            <span className="topbar-eyebrow">DOCUMIND WORKSPACE</span>
            <span className="topbar-page-title">{pageTitle}</span>
          </div>
          {(uploadedDocument || conversationDocumentId) && (
            <div
              className="topbar-document-pill"
              title={
                uploadedDocument?.originalFilename || 'Saved document association'
              }
            >
              <span className="topbar-status-dot" />
              <span>{uploadedDocument ? 'Document ready' : 'Document linked'}</span>
            </div>
          )}
        </header>
        <div className="workspace-content">{children}</div>
      </div>

      <SettingsDialog
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        theme={theme}
        density={density}
        error={settingsError}
        onThemeChange={(value) =>
          savePreference('documind-theme', value, setTheme)
        }
        onDensityChange={(value) =>
          savePreference('documind-chat-density', value, setDensity)
        }
      />
    </div>
  );
};

export default WorkspaceShell;
