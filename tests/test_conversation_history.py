import sqlite3
import tempfile
import unittest
from contextlib import asynccontextmanager, closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from backend import api
from backend.config import settings
from backend.conversation_store import get_conversation, initialize_database


class ConversationHistoryApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "history.sqlite3"
        initialize_database(self.database_path)
        self.original_lifespan = api.app.router.lifespan_context
        self.settings_patch = patch.object(
            api,
            "settings",
            replace(
                settings,
                conversation_database_path=self.database_path,
                upload_directory=Path(self.temporary_directory.name) / "uploads",
            ),
        )
        self.settings_patch.start()

        @asynccontextmanager
        async def test_lifespan(app):
            initialize_database(self.database_path)
            app.state.active_document_id = "active-document"
            app.state.vector_store = Mock()
            app.state.llm = object()
            yield

        api.app.router.lifespan_context = test_lifespan
        self.client_context = TestClient(api.app)
        self.client = self.client_context.__enter__()
        self.answer_patch = patch(
            "backend.api.answer_question",
            return_value={"answer": "A grounded answer.", "source_pages": [2, 4]},
        )
        self.answer_patch.start()

    def tearDown(self):
        self.answer_patch.stop()
        self.client_context.__exit__(None, None, None)
        api.app.router.lifespan_context = self.original_lifespan
        self.settings_patch.stop()
        self.temporary_directory.cleanup()

    def test_chat_persists_both_messages_sources_and_document_association(self):
        preflight = self.client.options(
            "/conversations",
            headers={
                "Origin": "http://localhost:5174",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(preflight.headers["access-control-allow-origin"], "http://localhost:5174")

        created = self.client.post(
            "/conversations", json={"title": "New conversation", "document_id": "doc-a"}
        )
        self.assertEqual(created.status_code, 201)
        conversation_id = created.json()["id"]

        response = self.client.post(
            "/chat",
            json={
                "question": "What is retrieval augmented generation?",
                "conversation_id": conversation_id,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["conversation_id"], conversation_id)
        self.assertEqual(response.json()["source_pages"], [2, 4])
        self.assertEqual(response.json()["answer_source"], "document")
        self.assertEqual(api.answer_question.call_args.args[3], "doc-a")

        detail = self.client.get(f"/conversations/{conversation_id}")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()
        self.assertEqual(body["title"], "What is retrieval augmented generation?")
        self.assertEqual(body["document_id"], "doc-a")
        self.assertEqual(
            [message["role"] for message in body["messages"]],
            ["user", "assistant"],
        )
        self.assertEqual(body["messages"][0]["content"], "What is retrieval augmented generation?")
        self.assertEqual(body["messages"][1]["source_pages"], [2, 4])
        self.assertEqual(body["messages"][1]["answer_source"], "document")
        self.assertIn("created_at", created.json())
        self.assertIn("updated_at", created.json())

        mixed_document = self.client.post(
            "/chat",
            json={
                "question": "Do not switch document context",
                "conversation_id": conversation_id,
                "document_id": "doc-b",
            },
        )
        self.assertEqual(mixed_document.status_code, 409)

    def test_conversation_detail_returns_only_the_requested_ordered_messages(self):
        conversation_a = self.client.post(
            "/conversations", json={"title": "Conversation A"}
        ).json()
        conversation_b = self.client.post(
            "/conversations", json={"title": "Conversation B"}
        ).json()
        api.answer_question.side_effect = lambda question, *_args: {
            "answer": f"Answer to {question}",
            "source_pages": [2, 4],
        }

        for conversation, questions in (
            (conversation_a, ["A first question", "A second question"]),
            (conversation_b, ["B first question", "B second question"]),
        ):
            for question in questions:
                response = self.client.post(
                    "/chat",
                    json={
                        "question": question,
                        "conversation_id": conversation["id"],
                    },
                )
                self.assertEqual(response.status_code, 200)

        detail_a = self.client.get(
            f"/conversations/{conversation_a['id']}"
        )
        detail_b = self.client.get(
            f"/conversations/{conversation_b['id']}"
        )
        self.assertEqual(
            [message["content"] for message in detail_a.json()["messages"]],
            [
                "A first question",
                "Answer to A first question",
                "A second question",
                "Answer to A second question",
            ],
        )
        self.assertEqual(
            [message["content"] for message in detail_b.json()["messages"]],
            [
                "B first question",
                "Answer to B first question",
                "B second question",
                "Answer to B second question",
            ],
        )
        self.assertEqual(
            [
                message["source_pages"]
                for message in detail_a.json()["messages"]
                if message["role"] == "assistant"
            ],
            [[2, 4], [2, 4]],
        )
        self.assertEqual(
            self.client.get("/conversations/not-a-real-conversation").status_code,
            404,
        )

    def test_search_rename_delete_and_cascade(self):
        conversation = self.client.post("/conversations", json={}).json()
        conversation_id = conversation["id"]
        response = self.client.post(
            "/chat",
            json={
                "question": "Explain database indexing",
                "conversation_id": conversation_id,
                "document_id": "doc-a",
            },
        )
        self.assertEqual(response.status_code, 200)

        by_question = self.client.get("/conversations", params={"q": "database indexing"})
        self.assertEqual([item["id"] for item in by_question.json()], [conversation_id])
        by_answer = self.client.get("/conversations", params={"q": "grounded answer"})
        self.assertEqual([item["id"] for item in by_answer.json()], [conversation_id])

        renamed = self.client.patch(
            f"/conversations/{conversation_id}", json={"title": "Indexing notes"}
        )
        self.assertEqual(renamed.status_code, 200)
        by_title = self.client.get("/conversations", params={"q": "Indexing notes"})
        self.assertEqual([item["id"] for item in by_title.json()], [conversation_id])

        uploaded_pdf = Path(self.temporary_directory.name) / "uploaded.pdf"
        uploaded_pdf.write_bytes(b"test PDF remains independent from history")
        deleted = self.client.delete(f"/conversations/{conversation_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get(f"/conversations/{conversation_id}").status_code, 404)
        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
                        (conversation_id,),
                    ).fetchone()[0],
                    0,
                )
        self.assertTrue(uploaded_pdf.exists())
        api.app.state.vector_store.delete.assert_not_called()

    def test_legacy_chat_creates_a_persisted_conversation_and_survives_reopen(self):
        response = self.client.post("/chat", json={"question": "A first question"})
        self.assertEqual(response.status_code, 200)
        conversation_id = response.json()["conversation_id"]
        self.assertEqual(
            get_conversation(self.database_path, conversation_id)["document_id"],
            "active-document",
        )

        initialize_database(self.database_path)
        reopened = get_conversation(self.database_path, conversation_id)
        self.assertEqual(len(reopened["messages"]), 2)
        self.assertEqual(reopened["messages"][1]["source_pages"], [2, 4])

    def test_general_mode_answers_without_a_document_or_chroma_access(self):
        question = "What is Java? Explain inheritance with a simple example."
        api.app.state.active_document_id = None
        api.app.state.vector_store = None
        api.app.state.embeddings = None

        with (
            patch(
                "backend.api.answer_general_question",
                return_value={
                    "answer": "Java supports inheritance.",
                    "source_pages": [],
                    "answer_source": "general",
                },
            ) as general_answer,
            patch("backend.api.create_vector_store") as create_store,
        ):
            response = self.client.post(
                "/chat",
                json={"question": question, "mode": "general"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer_source"], "general")
        self.assertEqual(response.json()["source_pages"], [])
        general_answer.assert_called_once_with(question, api.app.state.llm)
        create_store.assert_not_called()
        conversation = get_conversation(
            self.database_path, response.json()["conversation_id"]
        )
        self.assertIsNone(conversation["document_id"])
        self.assertEqual(conversation["messages"][1]["answer_source"], "general")

    def test_document_mode_requires_a_pdf(self):
        api.app.state.active_document_id = None
        response = self.client.post(
            "/chat",
            json={"question": "What does this document say?", "mode": "document"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("upload a PDF", response.json()["detail"])

    def test_hybrid_mode_without_a_document_uses_general_fallback(self):
        api.app.state.active_document_id = None
        api.app.state.vector_store = None

        with (
            patch(
                "backend.api.answer_hybrid_question",
                return_value={
                    "answer": "Java is a programming language.",
                    "source_pages": [],
                    "answer_source": "general",
                },
            ) as hybrid_answer,
            patch("backend.api.create_vector_store") as create_store,
        ):
            response = self.client.post(
                "/chat",
                json={"question": "What is Java?", "mode": "hybrid"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer_source"], "general")
        self.assertEqual(response.json()["source_pages"], [])
        self.assertIsNone(hybrid_answer.call_args.args[1])
        self.assertIsNone(hybrid_answer.call_args.args[3])
        create_store.assert_not_called()

    def test_existing_database_migrates_answer_source_without_losing_messages(self):
        legacy_path = Path(self.temporary_directory.name) / "legacy.sqlite3"
        with closing(sqlite3.connect(legacy_path)) as connection:
            connection.executescript(
                """
                CREATE TABLE conversations (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE messages (
                    id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL, content TEXT NOT NULL,
                    source_pages TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                INSERT INTO conversations VALUES (
                    'existing-conversation', 'Existing', 'created', 'updated'
                );
                INSERT INTO messages VALUES (
                    'existing-message', 'existing-conversation', 'assistant',
                    'Existing response', '[3]', 'created'
                );
                """
            )

        initialize_database(legacy_path)
        migrated = get_conversation(legacy_path, "existing-conversation")
        self.assertEqual(migrated["messages"][0]["content"], "Existing response")
        self.assertEqual(migrated["messages"][0]["source_pages"], [3])
        self.assertIsNone(migrated["messages"][0]["answer_source"])

    def test_failed_answer_still_keeps_the_user_question(self):
        conversation = self.client.post(
            "/conversations", json={"document_id": "doc-a"}
        ).json()
        with patch("backend.api.answer_question", side_effect=RuntimeError("model unavailable")):
            response = self.client.post(
                "/chat",
                json={
                    "question": "Keep this question",
                    "conversation_id": conversation["id"],
                },
            )
        self.assertEqual(response.status_code, 500)
        stored = get_conversation(self.database_path, conversation["id"])
        self.assertEqual([message["role"] for message in stored["messages"]], ["user"])

    def test_pdf_processing_failure_explains_ollama_embedding_dependency(self):
        with patch(
            "backend.api.run_in_threadpool",
            new_callable=AsyncMock,
            side_effect=RuntimeError("embedding service unavailable"),
        ):
            response = self.client.post(
                "/v1/upload",
                files={"file": ("sample.pdf", b"%PDF-1.4", "application/pdf")},
            )

        self.assertEqual(response.status_code, 500)
        self.assertIn("Ollama is running", response.json()["detail"])
        self.assertIn(settings.embedding_model, response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
