
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from langchain_chroma import Chroma
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field
from pypdf.errors import PdfReadError
from starlette.concurrency import run_in_threadpool

from backend.chunking import split_documents
from backend.config import settings
from backend.conversation_store import (
    create_conversation,
    delete_conversation,
    get_conversation,
    initialize_database,
    list_conversations,
    rename_conversation,
    save_message,
    set_conversation_document,
)
from backend.document_loader import load_pdf
from backend.embeddings import create_embeddings
from backend.rag_pipeline import (
    answer_general_question,
    answer_hybrid_question,
    answer_question,
)
from backend.vector_store import create_vector_store


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    initialize_database(settings.conversation_database_path)
    settings.upload_directory.mkdir(parents=True, exist_ok=True)
    app.state.embeddings = None
    app.state.vector_store = None
    app.state.llm = ChatOllama(
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=0,
    )
    app.state.active_document_id = None
    yield


def _get_vector_store(request: Request) -> Chroma:
    vector_store = request.app.state.vector_store
    if vector_store is None:
        embeddings = request.app.state.embeddings
        if embeddings is None:
            embeddings = create_embeddings()
            request.app.state.embeddings = embeddings
        vector_store = create_vector_store(embeddings)
        request.app.state.vector_store = vector_store
    return vector_store


app = FastAPI(
    title="DocuMind RAG Chatbot API",
    version="1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    question: str = Field(max_length=4000)
    conversation_id: str | None = None
    document_id: str | None = None
    mode: Literal["general", "document", "hybrid"] = "document"


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    source_pages: list[int]
    answer_source: Literal["document", "general"]


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=200)
    document_id: str | None = None


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    document_id: str | None = None


class ConversationMessage(BaseModel):
    id: str
    role: str
    content: str
    source_pages: list[int]
    answer_source: Literal["document", "general"] | None = None
    created_at: str


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessage]


@app.get("/")
def home():
    return {
        "message": "Welcome to DocuMind RAG Chatbot API",
        "status": "Running"
    }


@app.get("/conversations", response_model=list[ConversationSummary])
def conversations(
    query: str | None = Query(default=None, alias="q", max_length=200),
):
    return list_conversations(settings.conversation_database_path, query or "")


@app.post("/conversations", response_model=ConversationSummary, status_code=201)
def new_conversation(conversation: ConversationCreateRequest):
    title = conversation.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="A conversation title is required.")
    return create_conversation(
        settings.conversation_database_path,
        title=title,
        document_id=conversation.document_id,
    )


@app.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetail,
)
def conversation_detail(conversation_id: str):
    conversation = get_conversation(
        settings.conversation_database_path, conversation_id
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@app.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationSummary,
)
def update_conversation(
    conversation_id: str, update: ConversationRenameRequest
):
    title = update.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="A conversation title is required.")
    conversation = rename_conversation(
        settings.conversation_database_path, conversation_id, title
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@app.delete("/conversations/{conversation_id}", status_code=204)
def remove_conversation(conversation_id: str):
    deleted = delete_conversation(settings.conversation_database_path, conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return Response(status_code=204)


@app.post("/chat", response_model=ChatResponse)
def chat(chat_request: ChatRequest, request: Request):
    question = chat_request.question.strip()
    mode = chat_request.mode

    if not question:
        return {
            "conversation_id": chat_request.conversation_id or "",
            "answer": "Please enter a question.",
            "source_pages": [],
            "answer_source": "document" if mode == "document" else "general",
        }

    database_path = settings.conversation_database_path
    active_document_id = request.app.state.active_document_id
    conversation_id = chat_request.conversation_id
    conversation = None

    if conversation_id:
        conversation = get_conversation(database_path, conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")

    if mode == "general":
        document_id = conversation["document_id"] if conversation else None
    else:
        document_id = (
            conversation["document_id"]
            if conversation and conversation["document_id"]
            else chat_request.document_id or active_document_id
        )

    if mode == "document" and document_id is None:
        raise HTTPException(
            status_code=400,
            detail="Please upload a PDF before asking questions."
        )

    if mode != "general" and conversation and conversation["document_id"] and (
        chat_request.document_id
        and chat_request.document_id != conversation["document_id"]
    ):
        raise HTTPException(
            status_code=409,
            detail="This conversation is associated with a different document.",
        )

    try:
        if conversation is None:
            conversation = create_conversation(
                database_path,
                document_id=document_id if mode != "general" else None,
            )
            conversation_id = conversation["id"]
        elif mode != "general" and conversation["document_id"] is None and document_id:
            set_conversation_document(database_path, conversation_id, document_id)

        save_message(database_path, conversation_id, "user", question)
        if mode == "general":
            result = answer_general_question(question, request.app.state.llm)
        elif mode == "document":
            result = answer_question(
                question,
                _get_vector_store(request),
                request.app.state.llm,
                document_id,
                settings,
            )
        else:
            vector_store = _get_vector_store(request) if document_id else None
            result = answer_hybrid_question(
                question,
                vector_store,
                request.app.state.llm,
                document_id,
                settings,
            )

        answer_source = result.get(
            "answer_source",
            "document" if mode == "document" else "general",
        )
        save_message(
            database_path,
            conversation_id,
            "assistant",
            result["answer"],
            result["source_pages"],
            answer_source,
        )
        logger.info(
            "Answered a %s chat request for document %s in conversation %s.",
            mode,
            document_id or "none",
            conversation_id,
        )
        return {
            **result,
            "answer_source": answer_source,
            "conversation_id": conversation_id,
        }
    except Exception as exc:
        logger.exception("Chat request failed.")
        raise HTTPException(
            status_code=500,
            detail=(
                "Chat request failed. Check that Ollama is running and "
                "review server logs."
            ),
        ) from exc


def _process_pdf(
    file_path: Path,
    original_filename: str,
    document_id: str,
    vector_store: Chroma,
) -> int:
    try:
        documents = load_pdf(file_path)
    except (PdfReadError, OSError, ValueError) as exc:
        logger.warning("Could not read uploaded PDF %s.", file_path.name, exc_info=True)
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a readable PDF.",
        ) from exc

    if not documents:
        raise HTTPException(status_code=400, detail="No readable pages found.")

    chunks = split_documents(documents)
    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="No readable text found in PDF.",
        )

    for chunk in chunks:
        chunk.metadata["document_id"] = document_id
        chunk.metadata["original_filename"] = original_filename

    vector_store.add_documents(
        documents=chunks,
        ids=[str(uuid4()) for _ in chunks],
    )
    return len(chunks)


@app.post("/v1/upload")
async def upload_pdf(request: Request, file: UploadFile = File(...)):
    raw_filename = file.filename or ""
    original_filename = Path(raw_filename.replace("\\", "/")).name
    if not original_filename or Path(original_filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed.",
        )
    if file.size is not None and file.size > settings.max_pdf_upload_size:
        raise HTTPException(
            status_code=413,
            detail="PDF exceeds the configured upload size limit.",
        )

    filename = f"{uuid4().hex}_{original_filename}"
    file_path = settings.upload_directory / filename
    total_bytes = 0

    try:
        settings.upload_directory.mkdir(parents=True, exist_ok=True)
        with file_path.open("xb") as buffer:
            while True:
                data = await file.read(1024 * 1024)
                if not data:
                    break
                if total_bytes + len(data) > settings.max_pdf_upload_size:
                    raise HTTPException(
                        status_code=413,
                        detail="PDF exceeds the configured upload size limit.",
                    )
                buffer.write(data)
                total_bytes += len(data)

        if total_bytes == 0:
            raise HTTPException(
                status_code=400,
                detail="The uploaded PDF is empty.",
            )

        document_id = uuid4().hex
        inserted_count = await run_in_threadpool(
            _process_pdf,
            file_path,
            original_filename,
            document_id,
            _get_vector_store(request),
        )
        request.app.state.active_document_id = document_id

        return {
            "message": "PDF uploaded and processed successfully!",
            "filename": filename,
            "document_id": document_id,
            "inserted_count": inserted_count,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("PDF processing failed for %s.", filename)
        raise HTTPException(
            status_code=500,
            detail=(
                "PDF processing failed. Ensure Ollama is running and the "
                f"'{settings.embedding_model}' embedding model is available, "
                "then retry. Review server logs for details."
            ),
        ) from exc

    finally:
        await file.close()
