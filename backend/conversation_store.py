import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _connect(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def initialize_database(database_path: Path) -> None:
    with closing(_connect(database_path)) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                document_id TEXT
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL
                    REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                source_pages TEXT NOT NULL DEFAULT '[]',
                answer_source TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conversation_created
                ON messages(conversation_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_conversations_updated
                ON conversations(updated_at DESC);
            """
        )
        conversation_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(conversations)")
        }
        if "document_id" not in conversation_columns:
            connection.execute("ALTER TABLE conversations ADD COLUMN document_id TEXT")

        message_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(messages)")
        }
        if "source_pages" not in message_columns:
            connection.execute(
                "ALTER TABLE messages ADD COLUMN source_pages TEXT NOT NULL DEFAULT '[]'"
            )
        if "answer_source" not in message_columns:
            connection.execute("ALTER TABLE messages ADD COLUMN answer_source TEXT")
        connection.commit()


def create_conversation(
    database_path: Path,
    *,
    title: str = "New conversation",
    document_id: str | None = None,
) -> dict:
    conversation_id = str(uuid4())
    timestamp = _now()
    with closing(_connect(database_path)) as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO conversations (id, title, created_at, updated_at, document_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (conversation_id, title, timestamp, timestamp, document_id),
            )
    return {
        "id": conversation_id,
        "title": title,
        "created_at": timestamp,
        "updated_at": timestamp,
        "document_id": document_id,
    }


def list_conversations(database_path: Path, query: str = "") -> list[dict]:
    sql = """
        SELECT c.id, c.title, c.created_at, c.updated_at, c.document_id
        FROM conversations AS c
    """
    parameters: tuple[str, ...] = ()
    normalized_query = query.strip()
    if normalized_query:
        escaped_query = (
            normalized_query.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        sql += """
            WHERE c.title LIKE ? ESCAPE '\\'
                OR EXISTS (
                    SELECT 1 FROM messages AS m
                    WHERE m.conversation_id = c.id
                      AND m.content LIKE ? ESCAPE '\\'
                )
        """
        pattern = f"%{escaped_query}%"
        parameters = (pattern, pattern)
    sql += " ORDER BY c.updated_at DESC, c.id DESC"

    with closing(_connect(database_path)) as connection:
        rows = connection.execute(sql, parameters).fetchall()
    return [dict(row) for row in rows]


def get_conversation(database_path: Path, conversation_id: str) -> dict | None:
    with closing(_connect(database_path)) as connection:
        conversation = connection.execute(
            """
            SELECT id, title, created_at, updated_at, document_id
            FROM conversations WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()
        if conversation is None:
            return None

        messages = connection.execute(
            """
            SELECT id, role, content, source_pages, answer_source, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC, rowid ASC
            """,
            (conversation_id,),
        ).fetchall()

    result = dict(conversation)
    result["messages"] = [
        {
            **dict(message),
            "source_pages": json.loads(message["source_pages"]),
        }
        for message in messages
    ]
    return result


def rename_conversation(
    database_path: Path, conversation_id: str, title: str
) -> dict | None:
    with closing(_connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, _now(), conversation_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                """
                SELECT id, title, created_at, updated_at, document_id
                FROM conversations WHERE id = ?
                """,
                (conversation_id,),
            ).fetchone()
    return dict(row)


def set_conversation_document(
    database_path: Path, conversation_id: str, document_id: str
) -> bool:
    with closing(_connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """
                UPDATE conversations SET document_id = ?
                WHERE id = ? AND document_id IS NULL
                """,
                (document_id, conversation_id),
            )
            return cursor.rowcount > 0


def save_message(
    database_path: Path,
    conversation_id: str,
    role: str,
    content: str,
    source_pages: list[int] | None = None,
    answer_source: str | None = None,
) -> dict:
    timestamp = _now()
    message_id = str(uuid4())
    pages = source_pages or []
    with closing(_connect(database_path)) as connection:
        with connection:
            is_first_user_message = role == "user" and connection.execute(
                """
                SELECT 1 FROM messages
                WHERE conversation_id = ? AND role = 'user' LIMIT 1
                """,
                (conversation_id,),
            ).fetchone() is None

            connection.execute(
                """
                INSERT INTO messages
                    (
                        id, conversation_id, role, content, source_pages,
                        answer_source, created_at
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    conversation_id,
                    role,
                    content,
                    json.dumps(pages),
                    answer_source,
                    timestamp,
                ),
            )

            if is_first_user_message:
                title = " ".join(content.split())
                if len(title) > 60:
                    title = f"{title[:57].rstrip()}..."
                connection.execute(
                    """
                    UPDATE conversations
                    SET title = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (title or "New conversation", timestamp, conversation_id),
                )
            else:
                connection.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?",
                    (timestamp, conversation_id),
                )

    return {
        "id": message_id,
        "role": role,
        "content": content,
        "source_pages": pages,
        "answer_source": answer_source,
        "created_at": timestamp,
    }


def delete_conversation(database_path: Path, conversation_id: str) -> bool:
    with closing(_connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                "DELETE FROM conversations WHERE id = ?", (conversation_id,)
            )
            return cursor.rowcount > 0
