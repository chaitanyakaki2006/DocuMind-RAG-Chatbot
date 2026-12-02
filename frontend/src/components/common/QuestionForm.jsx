import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  FileText,
  LoaderCircle,
  Paperclip,
  Send,
} from 'lucide-react';
import { useChatStore } from '@/store/chatStore.js';

const QuestionForm = ({
  question,
  setQuestion,
  onSubmit,
  onDocumentUploaded,
  disabled = false,
}) => {
  const fileInputRef = useRef(null);
  const [formError, setFormError] = useState('');
  const uploadedDocument = useChatStore((state) => state.uploadedDocument);
  const conversationDocumentId = useChatStore(
    (state) => state.conversationDocumentId,
  );
  const chatMode = useChatStore((state) => state.chatMode);
  const setChatMode = useChatStore((state) => state.setChatMode);
  const uploadingDocument = useChatStore((state) => state.uploadingDocument);
  const uploadError = useChatStore((state) => state.uploadError);
  const uploadDocument = useChatStore((state) => state.uploadDocument);
  const inputRef = useRef(null);
  const availableDocument =
    uploadedDocument &&
    (!conversationDocumentId ||
      uploadedDocument.documentId === conversationDocumentId)
      ? uploadedDocument
      : null;
  const hasDocument = Boolean(
    conversationDocumentId || uploadedDocument?.documentId,
  );
  const requiresDocument = chatMode === "document" && !hasDocument;
  const modeHint = {
    general: "Answers from Llama 3.2",
    document: hasDocument
      ? `Grounded in ${uploadedDocument?.originalFilename || "this conversation's PDF"}`
      : "Upload a PDF to use Document AI",
    hybrid: hasDocument
      ? "Uses your PDF when relevant; otherwise Llama 3.2"
      : "Uses General AI until a PDF is selected",
  }[chatMode];

  useEffect(() => {
    if (!inputRef.current) return;
    inputRef.current.style.height = 'auto';
    inputRef.current.style.height = `${Math.min(inputRef.current.scrollHeight, 144)}px`;
  }, [question]);

  const handleFileChange = async (event) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;

    if (
      file.type !== 'application/pdf' &&
      !file.name.toLowerCase().endsWith('.pdf')
    ) {
      setFormError('Please choose a PDF file.');
      input.value = '';
      return;
    }

    setFormError('');
    const document = await uploadDocument(file);
    input.value = '';
    if (document) onDocumentUploaded?.();
  };

  const handleInputKeyDown = (event) => {
    if (
      event.key === 'Enter' &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  };

  return (
    <div className="question-form-wrap">
      <input
        ref={fileInputRef}
        className="visually-hidden-input"
        type="file"
        accept=".pdf,application/pdf"
        onChange={handleFileChange}
        disabled={uploadingDocument || disabled}
        aria-label="Choose a PDF to upload"
      />
      <div className="composer-meta-row">
        <label className="composer-mode-control" htmlFor="chat-mode">
          <span className="composer-mode-label">Mode</span>
          <select
            id="chat-mode"
            className="composer-mode-select"
            value={chatMode}
            onChange={(event) => setChatMode(event.target.value)}
            disabled={disabled || uploadingDocument}
          >
            <option value="general">General AI</option>
            <option value="document">Document AI</option>
            <option value="hybrid">Hybrid AI</option>
          </select>
        </label>
        <span className="composer-mode-hint">{modeHint}</span>
        {availableDocument && (
          <span className="composer-document-indicator" title={availableDocument.originalFilename}>
            <FileText size={13} />
            <span>{availableDocument.originalFilename}</span>
          </span>
        )}
      </div>
      <form className="question-composer" onSubmit={onSubmit}>
        <button
          type="button"
          className="composer-attach-button"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploadingDocument || disabled}
          aria-label="Attach or replace PDF"
          title="Attach or replace PDF"
        >
          {uploadingDocument ? (
            <LoaderCircle className="animate-spin" size={19} />
          ) : (
            <Paperclip size={19} />
          )}
        </button>
        <textarea
          ref={inputRef}
          className="composer-input"
          rows={1}
          placeholder={
            chatMode === "general"
              ? "Ask Llama 3.2 anything…"
              : chatMode === "document"
                ? hasDocument
                  ? "Ask a question about your document…"
                  : "Upload a PDF to use Document AI"
                : "Ask about your PDF or anything else…"
          }
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={handleInputKeyDown}
          disabled={disabled || uploadingDocument || requiresDocument}
          aria-label="Ask DocuMind a question"
        />
        <button
          type="submit"
          className="composer-send-button"
          disabled={
            disabled ||
            uploadingDocument ||
            requiresDocument ||
            !question.trim()
          }
          aria-label={disabled ? 'Waiting for an answer' : 'Send question'}
        >
          {disabled ? (
            <LoaderCircle className="animate-spin" size={18} />
          ) : (
            <Send size={17} />
          )}
        </button>
      </form>

      {(formError || uploadError) && (
        <p className="composer-error" role="alert">
          <AlertCircle size={15} />
          <span>{formError || uploadError}</span>
        </p>
      )}
      <div className="composer-hint">
        <span>
          {uploadingDocument
            ? 'Uploading and indexing PDF…'
            : availableDocument
              ? `Using ${availableDocument.originalFilename}`
              : chatMode === 'general'
                ? 'General AI works without a PDF'
                : 'Attach a PDF to use document context'}
        </span>
        <span>Enter to send · Shift + Enter for a new line</span>
      </div>
    </div>
  );
};

export { QuestionForm };
