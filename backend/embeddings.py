from pathlib import Path

from langchain_ollama import OllamaEmbeddings

from backend.chunking import split_documents
from backend.config import Settings, settings
from backend.document_loader import load_pdf


def create_embeddings(config: Settings = settings) -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=config.embedding_model,
        base_url=config.ollama_base_url,
    )


def main() -> None:
    pdf_path = Path(__file__).resolve().parent.parent / "documents" / "RTOS_Notes.pdf"
    documents = load_pdf(pdf_path)
    chunks = split_documents(documents)
    if not chunks:
        raise ValueError("The sample PDF contains no text to embed.")

    vector = create_embeddings().embed_query(chunks[0].page_content)
    print("Vector generated successfully.")
    print("Vector dimensions:", len(vector))
    print("First 10 values:", vector[:10])


if __name__ == "__main__":
    main()