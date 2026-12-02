import logging
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader


logger = logging.getLogger(__name__)


def load_pdf(file_path: str | Path):
    documents = PyPDFLoader(str(file_path)).load()
    logger.info("Loaded %d pages from PDF.", len(documents))
    return documents


def main() -> None:
    pdf_path = Path(__file__).resolve().parent.parent / "documents" / "RTOS_Notes.pdf"
    load_pdf(pdf_path)


if __name__ == "__main__":
    main()