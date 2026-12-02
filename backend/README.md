# RAG retrieval and citations

The chat pipeline filters Chroma results by the active `document_id`, requests
the configured top `RETRIEVAL_K` results, and retains results whose normalized
LangChain relevance score is at least `RELEVANCE_SCORE_THRESHOLD`. The default
is `5` results and `0.40`. Results are sorted by score, exact duplicate text on
the same page is removed, and the original zero-based PDF page metadata is
preserved.

The cutoff was checked against the existing local Chroma collection using the
installed `nomic-embed-text` model. The evaluation ran against a temporary copy
of the collection, not the persistent database. Seven queries about the
indexed RTOS and public-key cryptography notes were used as relevant probes;
two cross-topic questions were used as hard negatives. At `0.40`, every
relevant probe retained at least one result and neither hard negative retained
any. Raising the cutoff to `0.50` reduced the RSA probe from four candidate
chunks to one and the FCFS/SJF scheduling probe from five to one. This small
corpus-specific check informed the default; it is not a universal model
threshold.

The score cutoff cannot distinguish every nearby section within a document.
For ordinary questions, the pipeline keeps the smallest set of top-ranked
excerpts that covers the question's non-stopword terms; if none overlap, it
passes only the top-ranked excerpt. For list/category questions (for example,
ingredients, requirements, or steps), it expands the best-matching page to
include its other chunks, then retains only high-scoring bullet-form
continuations from later pages among the initial candidates. Continuation text
is cut at the first blank paragraph to avoid passing a following section (for
example, requirements) as list evidence. The relevance cutoff still applies.
This is a structure-based heuristic; numbered lists that continue onto another
page may need a more specific question or further retrieval tuning.

For complete-list questions, the prompt also requires the model to abstain
rather than claim a complete list when an excerpt states a total but the
available evidence does not support that many items.

For ordinary answers, Llama returns excerpt IDs—not page numbers—and the API
maps only valid IDs from excerpts supplied to the model back to their original
PDF pages. List/category questions use a plain text generation prompt so the
model can return complete multi-section lists. The API verifies each numbered
or bulleted item label against supplied excerpt text and derives sources from
the excerpts that support those labels; a count stated in the question or
evidence must match, or the API abstains. Missing, duplicate, invalid, or
unprovided IDs do not produce source badges. If the model marks the answer
unavailable or no valid evidence remains, the API returns the standard
missing-information response with no sources.

Summary requests retrieve chunks only from the conversation's associated
document rather than applying the normal similarity cutoff. Up to 40 chunks
are sampled across the document, and heading-only chunks are excluded so a
section title is not treated as an explanation. When a normal query has no
results above the configured relevance threshold, the retriever also tries
close spellings found in the returned document excerpts and keeps the best
document-scoped match. This is a conservative fallback, not general-purpose
spell checking. A heading without explanatory text still produces an
unavailable answer.

Tune these environment variables for a different corpus or embedding model:

- `RETRIEVAL_K`: maximum initial Chroma candidates per query (default `5`);
  list-page expansion additionally fetches chunks on the selected page and may
  retain qualifying bullet continuations from those initial candidates.
- `RELEVANCE_SCORE_THRESHOLD`: minimum normalized relevance score (default
  `0.40`, range `0` to `1`).

Legacy Chroma entries without a `document_id` are excluded by the document
filter. They are left untouched; no index migration or deletion is performed.

## Chat modes

`POST /chat` accepts a `mode` of `general`, `document`, or `hybrid`. The
default is `document` for compatibility with existing clients.

- `general` sends the question directly to the configured Ollama chat model.
  It does not initialize or query Chroma and does not require an uploaded PDF.
- `document` uses document-scoped retrieval and returns only supported answers
  with source pages. It requires a document association.
- `hybrid` uses document retrieval when a PDF is associated. If retrieval or
  grounded answering produces no cited evidence, it falls back to the general
  model. Without an associated PDF, it uses the general model directly.

Chat responses include `answer_source` (`document` or `general`) so the
frontend can label the answer. General answers always have an empty
`source_pages` array; they never receive invented PDF citations. The message
history stores this answer source so labels remain available after reload.

## Run mocked RAG tests

From Windows CMD at the project root:

```cmd
call venv\Scripts\activate.bat
python -m unittest discover -s tests -v
```

These tests use fake Chroma and model objects and do not require Ollama or write
to the persistent Chroma database.

## Persistent conversation history

The API initializes `conversation_history.db` in the project root on startup.
Set `CONVERSATION_DATABASE_PATH` to use another SQLite file. Initialization is
idempotent and adds missing conversation/document, source-page, and answer
source columns without deleting existing records.

The `conversations` table stores titles, timestamps, and the associated Chroma
`document_id`. The `messages` table stores user/assistant content, JSON source-page arrays,
and answer provenance; its foreign key cascades message deletion when a
conversation is deleted. Deleting a conversation does not modify uploaded PDFs
or the Chroma collection.

Conversation endpoints:

- `GET /conversations?q=...` lists conversations and searches titles and
  message content.
- `POST /conversations` creates a conversation; an optional `document_id`
  associates an already-uploaded document.
- `GET /conversations/{conversation_id}` returns chronological messages and
  source pages.
- `PATCH /conversations/{conversation_id}` accepts `{"title":"..."}`.
- `DELETE /conversations/{conversation_id}` deletes the conversation and its
  messages.
- `POST /chat` accepts `question`, `mode`, and optional `conversation_id` and
  `document_id`. Omitting the conversation ID remains supported and creates a
  new persisted conversation. Conversation-associated document IDs are used
  for retrieval so switching chats does not switch document context.

Run the API from the project root in Windows CMD:

```cmd
call venv\Scripts\activate.bat
uvicorn backend.api:app --reload --host 127.0.0.1 --port 8765
```

Run the requested React frontend from
`C:\Users\Asus\Downloads\front-end-rag-master\front-end-rag-master`:

```cmd
npm run dev -- --host 127.0.0.1 --port 5174
```
