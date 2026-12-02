import math
import os
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


def _configured_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    path = Path(value).expanduser() if value else default
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


def _positive_integer(name: str, default: int) -> int:
    value = os.getenv(name)
    try:
        result = int(value) if value is not None else default
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if result <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return result


def _bounded_float(name: str, default: float, minimum: float, maximum: float) -> float:
    value = os.getenv(name)
    try:
        result = float(value) if value is not None else default
    except ValueError as exc:
        raise ValueError(f"{name} must be a number from {minimum} to {maximum}.") from exc
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f"{name} must be a number from {minimum} to {maximum}.")
    return result


def _cors_origins() -> tuple[str, ...]:
    configured = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        (
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:5174,http://127.0.0.1:5174"
        ),
    )
    return tuple(origin.strip() for origin in configured.split(",") if origin.strip())


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    llm_model: str = os.getenv("LLM_MODEL", "llama3.2")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
    chroma_persist_directory: Path = _configured_path(
        "CHROMA_PERSIST_DIRECTORY", BASE_DIR / "chroma_db"
    )
    upload_directory: Path = _configured_path(
        "UPLOAD_DIRECTORY", BASE_DIR / "documents"
    )
    conversation_database_path: Path = _configured_path(
        "CONVERSATION_DATABASE_PATH", BASE_DIR / "conversation_history.db"
    )
    max_pdf_upload_size: int = _positive_integer(
        "MAX_PDF_UPLOAD_SIZE", 25 * 1024 * 1024
    )
    cors_allowed_origins: tuple[str, ...] = _cors_origins()
    retrieval_k: int = _positive_integer("RETRIEVAL_K", 5)
    relevance_score_threshold: float = _bounded_float(
        "RELEVANCE_SCORE_THRESHOLD", 0.4, 0.0, 1.0
    )


settings = Settings()
