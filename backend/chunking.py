
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.document_loader import load_pdf


def split_documents(documents, chunk_size: int = 500, chunk_overlap: int = 100):
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError(
            "chunk_overlap must be non-negative and smaller than chunk_size."
        )

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return text_splitter.split_documents(documents)


def main() -> None:
    pdf_path = Path(__file__).resolve().parent.parent / "documents" / "RTOS_Notes.pdf"
    documents = load_pdf(pdf_path)
    chunks = split_documents(documents)

    print(f"Total PDF pages: {len(documents)}")
    print(f"Total chunks: {len(chunks)}")
    for index, chunk in enumerate(chunks, start=1):
        page = chunk.metadata.get("page")
        page_number = page + 1 if page is not None else "unknown"
        print(f"Chunk {index}: page {page_number}")


if __name__ == "__main__":
    main()
