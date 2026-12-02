import { useId, useRef, useState } from 'react';
import { AlertCircle, Check, FileText, LoaderCircle, UploadCloud } from 'lucide-react';
import { useChatStore } from '@/store/chatStore.js';

const isPdfFile = (file) =>
  file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');

const DocumentDropzone = () => {
  const inputRef = useRef(null);
  const inputId = useId();
  const [dragging, setDragging] = useState(false);
  const [validationError, setValidationError] = useState('');
  const uploadedDocument = useChatStore((state) => state.uploadedDocument);
  const uploadingDocument = useChatStore((state) => state.uploadingDocument);
  const uploadError = useChatStore((state) => state.uploadError);
  const uploadDocument = useChatStore((state) => state.uploadDocument);

  const handleFile = async (file) => {
    if (!file) return;
    setValidationError('');

    if (!isPdfFile(file)) {
      setValidationError('Please choose a PDF file.');
      return;
    }

    await uploadDocument(file);
  };

  const handleInputChange = async (event) => {
    const input = event.currentTarget;
    await handleFile(input.files?.[0]);
    input.value = '';
  };

  const handleDrop = async (event) => {
    event.preventDefault();
    setDragging(false);
    await handleFile(event.dataTransfer.files?.[0]);
  };

  return (
    <section className="document-upload-section" aria-label="Upload a PDF document">
      <input
        ref={inputRef}
        id={inputId}
        className="visually-hidden-input"
        type="file"
        accept=".pdf,application/pdf"
        onChange={handleInputChange}
        disabled={uploadingDocument}
      />
      <div
        className={`upload-dropzone ${dragging ? 'upload-dropzone-active' : ''} ${
          uploadingDocument ? 'upload-dropzone-busy' : ''
        }`}
        onDragEnter={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragOver={(event) => event.preventDefault()}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) {
            setDragging(false);
          }
        }}
        onDrop={handleDrop}
      >
        <div className="upload-icon-wrap">
          {uploadingDocument ? (
            <LoaderCircle className="animate-spin" size={25} />
          ) : (
            <UploadCloud size={25} />
          )}
        </div>
        <div className="upload-copy">
          <h2>{uploadingDocument ? 'Reading your document' : 'Bring a document into the conversation'}</h2>
          <p>
            {uploadingDocument
              ? 'Uploading and indexing your PDF. This may take a moment.'
              : 'Drag and drop a PDF here, or choose a file from your device.'}
          </p>
          {!uploadingDocument && (
            <label className="upload-select-button" htmlFor={inputId}>
              <FileText size={16} />
              {uploadedDocument ? 'Replace PDF' : 'Choose PDF'}
            </label>
          )}
        </div>
        {uploadingDocument && (
          <div className="upload-progress-track" aria-label="Upload in progress">
            <span />
          </div>
        )}
      </div>

      {(validationError || uploadError) && (
        <p className="upload-feedback upload-feedback-error" role="alert">
          <AlertCircle size={16} />
          <span>{validationError || uploadError}</span>
        </p>
      )}

      {uploadedDocument && !uploadingDocument && (
        <div className="uploaded-document-card" role="status">
          <span className="uploaded-document-icon">
            <FileText size={18} />
          </span>
          <span className="uploaded-document-copy">
            <span className="uploaded-document-name">{uploadedDocument.originalFilename}</span>
            <span className="uploaded-document-meta">
              {uploadedDocument.insertedCount} text chunks indexed
            </span>
          </span>
          <span className="uploaded-document-ready">
            <Check size={14} />
            Ready
          </span>
        </div>
      )}
    </section>
  );
};

export default DocumentDropzone;
