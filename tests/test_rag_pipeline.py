import unittest
from dataclasses import replace

from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from backend.config import settings
from backend.rag_pipeline import (
    GroundedAnswer,
    MISSING_ANSWER,
    answer_general_question,
    answer_hybrid_question,
    answer_question,
    source_pages_for_documents,
)
from backend.retrieval import (
    retrieve_relevant_documents,
    retrieve_relevant_documents_with_query,
)


class FakeVectorStore:
    def __init__(self, matches):
        self.matches = matches
        self.calls = []

    def similarity_search_with_relevance_scores(self, query, k, filter):
        self.calls.append({"query": query, "k": k, "filter": filter})
        if "$and" in filter:
            filters = filter["$and"]
            return [
                match
                for match in self.matches
                if all(
                    match[0].metadata.get(key) == value
                    for item in filters
                    for key, value in item.items()
                )
            ][:k]
        return self.matches[:k]

    def get(self, where, include):
        self.calls.append({"where": where, "include": include})
        filters = where.get(
            "$and", [{key: value} for key, value in where.items()]
        )
        matching_documents = [
            document
            for document, _ in self.matches
            if all(
                document.metadata.get(key) == value
                for item in filters
                for key, value in item.items()
            )
        ]
        return {
            "metadatas": [document.metadata for document in matching_documents],
            "documents": [document.page_content for document in matching_documents],
        }


class FakeStructuredLLM:
    def __init__(self, result):
        self.result = result
        self.prompt = None
        self.invoke_count = 0
        self.schema = None
        self.method = None

    def with_structured_output(self, schema, method):
        self.schema = schema
        self.method = method
        return FakeStructuredInvoker(self)

    def invoke(self, prompt):
        self.prompt = prompt
        self.invoke_count += 1
        return AIMessage(content=self.result.answer)


class FakeStructuredInvoker:
    def __init__(self, llm):
        self.llm = llm

    def invoke(self, prompt):
        self.llm.prompt = prompt
        self.llm.invoke_count += 1
        return self.llm.result


class FakeGeneralLLM:
    def __init__(self, answer):
        self.answer = answer
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return AIMessage(content=self.answer)


def make_document(text, page, document_id="doc-a"):
    return Document(
        page_content=text,
        metadata={"page": page, "document_id": document_id},
    )


class RetrievalTests(unittest.TestCase):
    def test_short_rtos_definition_retrieves_definition_and_deadline_types(self):
        introduction = make_document(
            "A real-time operating system (RTOS) responds to events within "
            "predictable time constraints.",
            0,
        )
        deadline_types = make_document(
            "A hard real-time system must meet critical deadlines. A soft "
            "real-time system can tolerate occasional deadline misses.",
            0,
        )

        class RtosStore(FakeVectorStore):
            def similarity_search_with_relevance_scores(self, query, k, filter):
                self.calls.append({"query": query, "k": k, "filter": filter})
                if "hard real-time" in query.casefold():
                    return [(deadline_types, 0.82), (introduction, 0.78)]
                return [(introduction, 0.7)]

        store = RtosStore([])
        documents, effective_question = retrieve_relevant_documents_with_query(
            store,
            "What is RTOS?",
            "doc-a",
            k=5,
            relevance_threshold=0.4,
        )

        self.assertEqual(effective_question, "What is RTOS?")
        self.assertTrue(
            any("hard real-time" in call["query"].casefold() for call in store.calls)
        )
        self.assertIn(introduction, documents)
        self.assertIn(deadline_types, documents)
        self.assertEqual(source_pages_for_documents(documents), [1])

    def test_os_functionality_question_retrieves_multiple_relevant_sections(self):
        overview = make_document(
            "An operating system manages hardware and provides application "
            "services. Its responsibilities include process, memory, file, "
            "device, and security management.",
            0,
        )
        process_details = make_document(
            "Process management handles programs and tasks. Tasks can be ready, "
            "running, or blocked; a context switch changes the running task.",
            0,
        )
        memory_details = make_document(
            "Memory management allocates memory. Virtual memory, paging, page "
            "tables, and frames manage address spaces.",
            1,
        )
        scheduling_details = make_document(
            "CPU scheduling selects a ready task and determines which task runs.",
            0,
        )
        communication_details = make_document(
            "Interprocess communication lets processes exchange data through "
            "shared memory, message queues, pipes, or signals.",
            1,
        )
        unrelated = make_document("A public-key encryption algorithm.", 1, "doc-b")

        class OsFunctionalityStore(FakeVectorStore):
            def similarity_search_with_relevance_scores(self, query, k, filter):
                self.calls.append({"query": query, "k": k, "filter": filter})
                normalized_query = query.casefold()
                if "process management processes threads tasks" in normalized_query:
                    return [(process_details, 0.82), (unrelated, 0.99)]
                if "memory management memory allocation" in normalized_query:
                    return [(memory_details, 0.81), (unrelated, 0.99)]
                if "cpu scheduling scheduling criteria" in normalized_query:
                    return [(scheduling_details, 0.8), (unrelated, 0.99)]
                if "interprocess communication ipc" in normalized_query:
                    return [(communication_details, 0.79), (unrelated, 0.99)]
                return [(overview, 0.8), (unrelated, 0.99)]

        store = OsFunctionalityStore([])
        documents, _ = retrieve_relevant_documents_with_query(
            store,
            "Explain the basic functionalities of an operating system.",
            "doc-a",
            k=5,
            relevance_threshold=0.4,
        )

        self.assertGreaterEqual(len(store.calls), 5)
        self.assertIn(overview, documents)
        self.assertIn(process_details, documents)
        self.assertIn(memory_details, documents)
        self.assertIn(scheduling_details, documents)
        self.assertIn(communication_details, documents)
        self.assertNotIn(unrelated, documents)
        self.assertEqual(source_pages_for_documents(documents), [1, 2])

    def test_grounded_prompt_requests_complete_definitions_without_conflating_os_and_rtos(self):
        store = FakeVectorStore(
            [
                (
                    make_document(
                        "An operating system manages computer hardware and "
                        "provides services to applications. Its responsibilities "
                        "include process and memory management.",
                        0,
                    ),
                    0.82,
                )
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer=(
                    "An operating system manages hardware and provides "
                    "application services. Its responsibilities include process "
                    "and memory management."
                ),
                evidence_ids=[1],
            )
        )

        answer_question("What is OS?", store, llm, "doc-a")

        self.assertIn("For a definition question, state the definition first", llm.prompt)
        self.assertIn("Do not conflate an operating system with an RTOS", llm.prompt)
        self.assertIn("Do not reduce a supported explanation", llm.prompt)
        self.assertIn("include that list", llm.prompt)
        self.assertIn("supported answer must not have an empty evidence_ids list", llm.prompt)

    def test_exact_source_sentences_receive_citations_when_model_omits_evidence_ids(self):
        source = (
            "An operating system (OS) is system software that manages computer "
            "hardware and provides services to application programs. Its "
            "responsibilities include process management, memory management, "
            "file management, device management, and security."
        )
        store = FakeVectorStore([(make_document(source, 0), 0.82)])
        llm = FakeStructuredLLM(
            GroundedAnswer(answer=source, evidence_ids=[])
        )

        result = answer_question("What is OS?", store, llm, "doc-a")

        self.assertEqual(result["answer"], source)
        self.assertEqual(result["source_pages"], [1])

    def test_uncited_paraphrase_without_exact_source_support_still_abstains(self):
        source = (
            "An operating system manages computer hardware and provides "
            "services to application programs."
        )
        store = FakeVectorStore([(make_document(source, 0), 0.82)])
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="An operating system automatically writes application programs.",
                evidence_ids=[],
            )
        )

        result = answer_question("What is OS?", store, llm, "doc-a")

        self.assertEqual(result, {"answer": MISSING_ANSWER, "source_pages": []})

    def test_os_definition_includes_the_source_responsibilities(self):
        source = (
            "An operating system (OS) is system software that manages computer "
            "hardware and provides services to application programs. Its "
            "responsibilities include process management, memory management, "
            "file management, device management, and security."
        )
        store = FakeVectorStore([(make_document(source, 0), 0.82)])
        llm = FakeStructuredLLM(GroundedAnswer(answer="unused", evidence_ids=[]))

        result = answer_question("What is OS?", store, llm, "doc-a")

        self.assertIn("Its responsibilities include process management", result["answer"])
        self.assertEqual(result["source_pages"], [1])
        self.assertEqual(llm.invoke_count, 0)

    def test_rtos_definition_does_not_inherit_the_general_os_definition(self):
        first_chunk = make_document(
            "An operating system (OS) is system software that manages computer "
            "hardware and provides services to application programs. A real-time "
            "operating system (RTOS) is designed to respond to events within "
            "predictable",
            0,
        )
        continuation = make_document(
            "time constraints. In an RTOS, correctness depends not only on the "
            "logical result but also on when the result is produced. A hard "
            "real-time system must meet critical deadlines; missing a deadline "
            "is considered a system failure. A soft real-time system can "
            "tolerate occasional deadline misses.",
            0,
        )
        store = FakeVectorStore(
            [(first_chunk, 0.82), (continuation, 0.8)]
        )
        llm = FakeStructuredLLM(GroundedAnswer(answer="unused", evidence_ids=[]))

        result = answer_question("What is RTOS?", store, llm, "doc-a")

        self.assertIn("predictable time constraints", result["answer"])
        self.assertIn("hard real-time system must meet critical deadlines", result["answer"])
        self.assertNotIn("manages computer hardware", result["answer"])
        self.assertEqual(result["source_pages"], [1])
        self.assertEqual(llm.invoke_count, 0)

    def test_os_functionality_answer_uses_supporting_sections_and_original_pages(self):
        page_one = make_document(
            "An operating system (OS) is system software that manages computer "
            "hardware and provides services to application programs. Its "
            "responsibilities include process management, memory management, "
            "file management, device management, and security. "
            "A task commonly moves among states such as ready, running, and blocked. "
            "CPU scheduling selects a ready task to run. "
            "Memory management tracks which parts of main memory are in use and "
            "allocates memory to processes or tasks. Virtual memory gives each "
            "process a logical address space that is translated to physical memory. "
            "Paging divides virtual memory into fixed-size pages and physical "
            "memory into frames. A page table records the mapping from virtual "
            "pages to physical frames.",
            0,
        )
        page_two = make_document(
            "Interprocess communication allows processes or tasks to exchange "
            "data and coordinate activity. Common mechanisms include shared "
            "memory, message queues, mailboxes, pipes, signals, and event flags.",
            1,
        )
        store = FakeVectorStore([(page_one, 0.82), (page_two, 0.8)])
        llm = FakeStructuredLLM(GroundedAnswer(answer="unused", evidence_ids=[]))

        result = answer_question(
            "Explain the basic functionalities of an operating system.",
            store,
            llm,
            "doc-a",
        )

        self.assertIn("Memory management", result["answer"])
        self.assertIn("Paging divides virtual memory", result["answer"])
        self.assertIn("Interprocess communication allows", result["answer"])
        self.assertNotIn("file management includes", result["answer"].casefold())
        self.assertEqual(result["source_pages"], [1, 2])
        self.assertEqual(llm.invoke_count, 0)

    def test_general_ai_answers_without_retrieval_for_programming_and_general_questions(self):
        questions = [
            "What is Java? Explain inheritance with a simple example.",
            "Write a Python program for binary search.",
            "Explain machine learning.",
        ]
        llm = FakeGeneralLLM("A general answer.")

        for question in questions:
            with self.subTest(question=question):
                result = answer_general_question(question, llm)
                self.assertEqual(result["answer"], "A general answer.")
                self.assertEqual(result["source_pages"], [])
                self.assertEqual(result["answer_source"], "general")

        self.assertEqual(llm.prompts, questions)

    def test_hybrid_ai_falls_back_to_general_when_document_has_no_relevant_evidence(self):
        store = FakeVectorStore(
            [(make_document("A section about unrelated cryptography.", 0), 0.2)]
        )
        llm = FakeGeneralLLM("Java is a programming language.")

        result = answer_hybrid_question(
            "What is Java?",
            store,
            llm,
            "doc-a",
            replace(settings, relevance_score_threshold=0.4),
        )

        self.assertEqual(result["answer"], "Java is a programming language.")
        self.assertEqual(result["source_pages"], [])
        self.assertEqual(result["answer_source"], "general")
        self.assertEqual(len(store.calls), 1)

    def test_hybrid_ai_uses_document_answer_when_relevant_evidence_exists(self):
        store = FakeVectorStore(
            [(make_document("Hard real-time systems meet strict deadlines.", 2), 0.8)]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="Hard real-time systems meet strict deadlines.",
                evidence_ids=[1],
            )
        )

        result = answer_hybrid_question(
            "Explain real-time operating systems.",
            store,
            llm,
            "doc-a",
        )

        self.assertEqual(result["answer_source"], "document")
        self.assertEqual(result["source_pages"], [3])

    def test_hybrid_ai_without_a_document_uses_general_model_without_vector_store(self):
        llm = FakeGeneralLLM("A general answer.")

        result = answer_hybrid_question("What is Java?", None, llm, None)

        self.assertEqual(result["answer_source"], "general")
        self.assertEqual(result["source_pages"], [])
        self.assertEqual(llm.prompts, ["What is Java?"])

    def test_document_ai_answers_requested_rt_os_types_from_evidence(self):
        store = FakeVectorStore(
            [
                (
                    make_document(
                        "Hard real-time operating systems guarantee deadlines. "
                        "Soft real-time operating systems prioritize tasks but "
                        "can tolerate occasional missed deadlines.",
                        1,
                    ),
                    0.82,
                )
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer=(
                    "The types are:\n"
                    "- Hard real-time\n"
                    "- Soft real-time"
                ),
                evidence_ids=[1],
            )
        )

        result = answer_question(
            "Explain the different types of real-time operating systems according to my PDF.",
            store,
            llm,
            "doc-a",
        )

        self.assertIn("Hard real-time operating systems", llm.prompt)
        self.assertEqual(result["source_pages"], [2])

    def test_document_ai_answers_six_public_key_ingredients_from_evidence(self):
        store = FakeVectorStore(
            [
                (
                    make_document(
                        "A public-key encryption scheme has six ingredients: "
                        "plaintext, encryption algorithm, public key, private "
                        "key, ciphertext, and decryption algorithm.",
                        0,
                    ),
                    0.82,
                )
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer=(
                    "The six ingredients are:\n"
                    "1. Plaintext\n"
                    "2. Encryption algorithm\n"
                    "3. Public key\n"
                    "4. Private key\n"
                    "5. Ciphertext\n"
                    "6. Decryption algorithm"
                ),
                evidence_ids=[1],
            )
        )

        result = answer_question(
            "What are the six ingredients of public-key cryptography?",
            store,
            llm,
            "doc-a",
        )

        self.assertEqual(result["source_pages"], [1])
        self.assertIn("Decryption algorithm", result["answer"])

    def test_corrects_a_clear_question_typo_when_initial_retrieval_misses(self):
        decryption_document = make_document(
            "The decryption process restores the original plaintext from ciphertext.",
            0,
        )
        encryption_document = make_document(
            "Encryption transforms plaintext into ciphertext.",
            1,
        )

        class TypoAwareStore(FakeVectorStore):
            def similarity_search_with_relevance_scores(self, query, k, filter):
                self.calls.append({"query": query, "k": k, "filter": filter})
                normalized_query = query.casefold()
                if "dencyption" in normalized_query:
                    return [(decryption_document, 0.27)]
                if "decryption" in normalized_query:
                    return [(decryption_document, 0.75)]
                return [(encryption_document, 0.55)]

        store = TypoAwareStore([])
        documents = retrieve_relevant_documents(
            store,
            "What is dencyption?",
            "doc-a",
            k=5,
            relevance_threshold=0.4,
        )

        self.assertEqual(len(documents), 1)
        self.assertTrue(
            any("decryption" in call["query"].casefold() for call in store.calls[1:])
        )
        self.assertIn("decryption process", documents[0].page_content)

        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="Decryption restores the original plaintext.",
                evidence_ids=[1],
            )
        )
        result = answer_question("What is dencyption?", store, llm, "doc-a")
        self.assertIn("QUESTION:\n\nWhat is decryption?", llm.prompt)
        self.assertEqual(result["source_pages"], [1])

    def test_document_summary_uses_document_scoped_chunks_even_when_query_is_broad(self):
        store = FakeVectorStore(
            [
                (make_document("Public-key cryptography uses paired keys.", 0), 0.27),
                (make_document("ElGamal is one topic named in the notes.", 2), 0.21),
                (make_document("RSA ALGORITHM:", 3), 0.19),
                (make_document("Unrelated content.", 1, "doc-b"), 0.99),
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="The notes introduce public-key cryptography and related topics.",
                evidence_ids=[1, 2],
            )
        )

        result = answer_question("Summarize the PDF", store, llm, "doc-a")

        self.assertIn("Public-key cryptography uses paired keys", llm.prompt)
        self.assertIn("ElGamal is one topic", llm.prompt)
        self.assertNotIn("RSA ALGORITHM:", llm.prompt)
        self.assertNotIn("Unrelated content", llm.prompt)
        self.assertEqual(result["source_pages"], [1, 3])

    def test_explaining_the_entire_pdf_uses_document_scoped_chunks(self):
        store = FakeVectorStore(
            [
                (make_document("The first section introduces encryption.", 0), 0.27),
                (make_document("The final section describes decryption.", 1), 0.21),
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="The document covers encryption and decryption.",
                evidence_ids=[1, 2],
            )
        )

        result = answer_question("explain the entire pdf", store, llm, "doc-a")

        self.assertIn("You are DocuMind, a PDF summarizer.", llm.prompt)
        self.assertIn("The first section introduces encryption.", llm.prompt)
        self.assertIn("The final section describes decryption.", llm.prompt)
        self.assertEqual(result["source_pages"], [1, 2])
        self.assertEqual(store.calls[0]["where"], {"document_id": "doc-a"})

    def test_ranks_relevant_chunks_deduplicates_and_applies_threshold(self):
        duplicate = "CPU scheduling selects a ready task to run."
        store = FakeVectorStore(
            [
                (make_document(duplicate, 0), 0.45),
                (make_document(f"  {duplicate}  ", 0), 0.80),
                (make_document("A low relevance result.", 1), 0.39),
                (make_document("Unrelated document.", 1, "doc-b"), 0.99),
                (make_document("Scheduling criteria include waiting time.", 2), 0.60),
            ]
        )

        documents = retrieve_relevant_documents(
            store,
            "How does CPU scheduling work?",
            "doc-a",
            k=5,
            relevance_threshold=0.4,
        )

        self.assertEqual(len(documents), 1)
        self.assertEqual(
            documents[0].page_content.strip(),
            "CPU scheduling selects a ready task to run.",
        )
        self.assertEqual(store.calls[0]["filter"], {"document_id": "doc-a"})

    def test_irrelevant_results_are_rejected_without_calling_the_llm(self):
        store = FakeVectorStore([(make_document("Only unrelated content.", 0), 0.36)])
        llm = FakeStructuredLLM(GroundedAnswer(answer="unexpected", evidence_ids=[1]))

        result = answer_question(
            "What is public-key cryptography?",
            store,
            llm,
            "doc-a",
            replace(settings, relevance_score_threshold=0.4),
        )

        self.assertEqual(result, {"answer": MISSING_ANSWER, "source_pages": []})
        self.assertEqual(llm.invoke_count, 0)

    def test_empty_retrieval_returns_no_answer_and_no_sources(self):
        store = FakeVectorStore([])
        llm = FakeStructuredLLM(GroundedAnswer(answer="unexpected", evidence_ids=[1]))

        result = answer_question("Question with no matches", store, llm, "doc-a")

        self.assertEqual(result, {"answer": MISSING_ANSWER, "source_pages": []})
        self.assertEqual(llm.invoke_count, 0)

    def test_retrieval_is_filtered_to_the_selected_document(self):
        store = FakeVectorStore(
            [
                (make_document("Other file content.", 4, "doc-b"), 0.99),
                (make_document("Selected file content.", 1, "doc-a"), 0.65),
            ]
        )

        documents = retrieve_relevant_documents(
            store,
            "Question",
            "doc-a",
            k=5,
            relevance_threshold=0.4,
        )

        self.assertEqual([doc.page_content for doc in documents], ["Selected file content."])
        self.assertEqual(store.calls[0]["filter"], {"document_id": "doc-a"})

    def test_missing_information_has_no_citations(self):
        store = FakeVectorStore([(make_document("A relevant section.", 2), 0.75)])
        llm = FakeStructuredLLM(
            GroundedAnswer(answer=MISSING_ANSWER, evidence_ids=[1])
        )

        result = answer_question("Unanswered question", store, llm, "doc-a")

        self.assertEqual(result, {"answer": MISSING_ANSWER, "source_pages": []})

    def test_heading_only_context_is_explicitly_not_evidence_of_an_explanation(self):
        store = FakeVectorStore(
            [(make_document("8. Topics for Further Study", 5), 0.82)]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(answer=MISSING_ANSWER, evidence_ids=[])
        )

        result = answer_question("Explain the topic.", store, llm, "doc-a")

        self.assertEqual(result["answer"], MISSING_ANSWER)
        self.assertIn("A title, heading, or topic label", llm.prompt)

    def test_multiple_sections_are_passed_separately_and_citations_are_validated(self):
        store = FakeVectorStore(
            [
                (make_document("Section A: the first supported fact.", 0), 0.80),
                (make_document("Section B: the second supported fact.", 2), 0.70),
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="The document distinguishes both points.",
                evidence_ids=[2, 1, 2, 99],
            )
        )

        result = answer_question(
            "Compare the first and second facts.", store, llm, "doc-a"
        )

        self.assertEqual(result["source_pages"], [1, 3])
        self.assertIn("[Excerpt 1 | Page 1]", llm.prompt)
        self.assertIn("[Excerpt 2 | Page 3]", llm.prompt)
        self.assertIn("answer every part in the order asked", llm.prompt)

    def test_source_pages_are_one_based_sorted_and_unique(self):
        documents = [
            make_document("First excerpt.", 2),
            make_document("Another excerpt on the same page.", 2),
            make_document("Later page excerpt.", 5),
            Document(page_content="Missing page metadata.", metadata={}),
        ]

        self.assertEqual(source_pages_for_documents(documents), [3, 6])

    def test_duplicate_and_unretrieved_source_pages_are_removed(self):
        store = FakeVectorStore(
            [
                (make_document("Alpha statement supporting excerpt.", 1), 0.80),
                (make_document("Beta statement supporting excerpt.", 1), 0.70),
                (make_document("Gamma statement supporting excerpt.", 3), 0.60),
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer="Supported response.",
                evidence_ids=[1, 2, 2, 99],
            )
        )

        result = answer_question("Explain the alpha and beta statements.", store, llm, "doc-a")

        self.assertEqual(result["source_pages"], [2])

    def test_complete_list_uses_all_supporting_pages_and_excludes_other_sections(self):
        store = FakeVectorStore(
            [
                (
                    make_document(
                        "A public-key cryptosystem defines six ingredients: plaintext, "
                        "encryption algorithm, and public/private keys.",
                        0,
                    ),
                    0.80,
                ),
                (
                    make_document(
                        "Applications include encryption and key exchange.",
                        2,
                    ),
                    0.70,
                ),
                (
                    make_document(
                        "\ufffd Key exchange: Two sides cooperate to exchange a "
                        "session key.\n\nRequirements for Public-Key Cryptography:\n\n"
                        "1. It is computationally easy to generate a key pair.",
                        2,
                    ),
                    0.65,
                ),
                (
                    make_document(
                        "Ciphertext and decryption algorithm complete the five "
                        "ingredients described on this page.",
                        0,
                    ),
                    0.55,
                ),
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer=(
                    "The six ingredients are:\n"
                    "1. Plaintext\n"
                    "2. Encryption algorithm\n"
                    "3. Public and private keys\n"
                    "4. Ciphertext\n"
                    "5. Decryption algorithm\n"
                    "6. Key exchange"
                ),
                evidence_ids=[1],
            )
        )

        result = answer_question(
            "List the ingredients of a public-key cryptosystem.",
            store,
            llm,
            "doc-a",
            replace(settings, retrieval_k=3),
        )

        self.assertIn("Ciphertext and decryption algorithm", llm.prompt)
        self.assertIn("Key exchange: Two sides cooperate", llm.prompt)
        self.assertNotIn("Requirements for Public-Key Cryptography", llm.prompt)
        self.assertNotIn("Applications include encryption", llm.prompt)
        self.assertEqual(result["source_pages"], [1, 3])

    def test_incomplete_counted_list_is_rejected_without_citations(self):
        store = FakeVectorStore(
            [
                (
                    make_document(
                        "A scheme has six ingredients: plaintext, encryption "
                        "algorithm, public and private keys, ciphertext, and "
                        "decryption algorithm.",
                        0,
                    ),
                    0.80,
                )
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer=(
                    "The six ingredients are:\n"
                    "1. Plaintext\n"
                    "2. Encryption algorithm\n"
                    "3. Public and private keys\n"
                    "4. Ciphertext\n"
                    "5. Decryption algorithm"
                ),
                evidence_ids=[1],
            )
        )

        result = answer_question(
            "List the ingredients of a public-key cryptosystem.",
            store,
            llm,
            "doc-a",
        )

        self.assertEqual(result, {"answer": MISSING_ANSWER, "source_pages": []})

    def test_multi_section_list_answers_every_requested_category(self):
        store = FakeVectorStore(
            [
                (
                    make_document(
                        "Applications for Public-Key Cryptosystems:\n"
                        "\ufffd Encryption/decryption: encrypt with the recipient's key.\n"
                        "\ufffd Digital signature: sign with the sender's private key.",
                        2,
                    ),
                    0.80,
                ),
                (
                    make_document(
                        "\ufffd Key exchange: Two sides exchange a session key.\n\n"
                        "Requirements for Public-Key Cryptography:\n"
                        "1. Requirement one is supported.",
                        2,
                    ),
                    0.70,
                ),
                (
                    make_document("2. Requirement two is supported.", 2),
                    0.60,
                ),
            ]
        )
        llm = FakeStructuredLLM(
            GroundedAnswer(
                answer=(
                    "Applications:\n"
                    "- Encryption/decryption\n"
                    "- Digital signature\n"
                    "- Key exchange\n"
                    "Requirements:\n"
                    "1. Requirement one\n"
                    "2. Requirement two"
                ),
                evidence_ids=[],
            )
        )

        result = answer_question(
            "What are the applications and requirements for public-key cryptography?",
            store,
            llm,
            "doc-a",
            replace(settings, retrieval_k=3),
        )

        self.assertIn("Applications:", result["answer"])
        self.assertIn("Requirements:", result["answer"])
        self.assertEqual(result["source_pages"], [3])


if __name__ == "__main__":
    unittest.main()
