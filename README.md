# DocuMind – Hybrid AI Document Assistant

DocuMind is a hybrid AI-powered document assistant that combines Large Language Models (LLMs) with Retrieval-Augmented Generation (RAG) to provide intelligent responses to user queries.

It supports general AI conversations, document-based question answering, and hybrid responses using locally running AI models.

## Key Features

- **General AI:** Ask questions and receive responses from the LLM without requiring an uploaded document.
- **Document AI:** Upload PDF documents and ask questions based on their contents.
- **Hybrid AI:** Uses relevant document context when available and falls back to general AI when the document does not contain the answer.
- **PDF Processing:** Extracts and splits PDF content into manageable text chunks.
- **Semantic Search:** Retrieves relevant document chunks using vector embeddings.
- **Source References:** Provides document page references for supported answers.
- **Conversation History:** Stores conversations for later access.
- **Local AI Processing:** Uses Ollama to run language and embedding models locally.

## Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React.js, Vite, CSS |
| Backend | Python, FastAPI |
| LLM | Llama 3.2 |
| LLM Runtime | Ollama |
| Embedding Model | nomic-embed-text |
| RAG Framework | LangChain |
| Vector Database | ChromaDB |
| PDF Processing | PyPDF |
| Testing | Pytest |

## System Architecture

```text
             User
              |
              v
       React Frontend
              |
              v
        FastAPI Backend
              |
       +------+------+
       |             |
       v             v
   PDF Upload    User Query
       |             |
       v             v
  Text Extraction  Query Embedding
       |             |
       v             v
  Text Chunking   ChromaDB Search
       |             |
       v             v
  Embeddings      Relevant Context
       |             |
       v             v
       ChromaDB <----+
              |
              v
         Llama 3.2
          (Ollama)
              |
              v
       Generated Answer
              |
              v
        React Frontend
```

## RAG Workflow

1. User uploads a PDF document.
2. The backend extracts text from the PDF.
3. The extracted text is divided into smaller chunks.
4. The `nomic-embed-text` model converts chunks into vector embeddings.
5. ChromaDB stores the embeddings.
6. When a user asks a question, the query is converted into an embedding.
7. Relevant document chunks are retrieved through semantic search.
8. Retrieved context and the question are passed to Llama 3.2.
9. The model generates a context-grounded answer with source references.

## AI Modes

| Mode | Description |
|---|---|
| General AI | Answers general questions using Llama 3.2 |
| Document AI | Answers using uploaded PDF content |
| Hybrid AI | Uses document context when relevant; otherwise uses General AI |

## Project Structure

```text
DocuMind-RAG-Chatbot/
│
├── backend/
│   ├── api.py
│   ├── config.py
│   ├── chunking.py
│   ├── document_loader.py
│   ├── embeddings.py
│   ├── vector_store.py
│   ├── retrieval.py
│   ├── rag_pipeline.py
│   └── conversation_store.py
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── store/
│   ├── package.json
│   └── vite.config.js
│
├── tests/
│   ├── test_rag_pipeline.py
│   └── test_conversation_history.py
│
├── main.py
├── requirements.txt
├── .gitignore
└── README.md
```

## Installation and Setup

### Prerequisites

- Python
- Node.js and npm
- Ollama
- Git

### 1. Clone the repository

```bash
git clone https://github.com/chaitanyakaki2006/DocuMind-RAG-Chatbot.git
cd DocuMind-RAG-Chatbot
```

### 2. Set up Ollama

Install Ollama and download the required models:

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```

Ensure the Ollama service is running.

### 3. Set up the backend

Create and activate a Python virtual environment:

```bash
python -m venv venv
```

Windows CMD:

```cmd
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8765
```

Backend URL:

`http://127.0.0.1:8765`

### 4. Set up the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

`http://localhost:5173`

## Testing

Run the backend tests:

```bash
pytest -v
```

## Future Enhancements

- Support for additional document formats.
- Improved retrieval and reranking strategies.
- More local and cloud LLM options.
- Enhanced document management.
- Deployment and scalability improvements.

## Developer

**Kaki Chaitanya**

GitHub: https://github.com/chaitanyakaki2006

---

Built with React, FastAPI, Langchain

## Application Preview

![DocuMind Dashboard](documind-dashboard.png)

