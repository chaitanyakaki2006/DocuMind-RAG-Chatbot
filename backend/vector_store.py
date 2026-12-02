from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from backend.chunking import split_documents
from backend.config import Settings, settings
from backend.document_loader import load_pdf
from backend.embeddings import create_embeddings


def create_vector_store(
    embeddings: Embeddings, config: Settings = settings
) -> Chroma:
    return Chroma(
        collection_name="documind_documents",
        embedding_function=embeddings,
        persist_directory=str(config.chroma_persist_directory),
    )


def main() -> None:
    pdf_path = Path(__file__).resolve().parent.parent / "documents" / "RTOS_Notes.pdf"
    chunks = split_documents(load_pdf(pdf_path))
    if not chunks:
        raise ValueError("The sample PDF contains no text to store.")

    vector_store = create_vector_store(create_embeddings())
    vector_store.add_documents(chunks)
    print("Documents stored successfully.")
    print("Total chunks stored:", vector_store._collection.count())
    results = vector_store.similarity_search(
        "What is a real-time operating system?", k=3
    )
    print("Search results:", len(results))


if __name__ == "__main__":
    main()