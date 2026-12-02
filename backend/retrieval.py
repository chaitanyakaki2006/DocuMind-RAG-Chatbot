import logging
import math
import re
from difflib import get_close_matches
from itertools import islice, product

from langchain_core.documents import Document


logger = logging.getLogger(__name__)
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_TYPO_STOP_WORDS = {
    "about",
    "could",
    "please",
    "should",
    "would",
}
_LIST_REQUEST_TERMS = {
    "advantage",
    "advantages",
    "application",
    "applications",
    "benefit",
    "benefits",
    "component",
    "components",
    "element",
    "elements",
    "feature",
    "features",
    "ingredient",
    "ingredients",
    "list",
    "phase",
    "phases",
    "principle",
    "principles",
    "requirement",
    "requirements",
    "stage",
    "stages",
    "step",
    "steps",
    "type",
    "types",
}
_QUESTION_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "between",
    "can",
    "compare",
    "could",
    "describe",
    "does",
    "do",
    "explain",
    "give",
    "how",
    "i",
    "in",
    "is",
    "it",
    "list",
    "me",
    "of",
    "on",
    "please",
    "tell",
    "that",
    "the",
    "these",
    "this",
    "those",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "would",
}
_OS_FUNCTION_TERMS = {
    "function",
    "functionality",
    "functionalities",
    "functions",
    "responsibilities",
    "responsibility",
}


def _terms(text: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(text.casefold()))


def _document_query_expansions(question: str) -> list[str]:
    terms = _terms(question)
    references_rtos = "rtos" in terms or (
        {"real", "time", "operating"}.issubset(terms)
        and bool(terms.intersection({"system", "systems"}))
    )
    references_os = "os" in terms or (
        "operating" in terms and bool(terms.intersection({"system", "systems"}))
    )
    asks_about_functions = bool(terms.intersection(_OS_FUNCTION_TERMS))
    expansions = []

    if references_rtos:
        expansions.extend(
            [
                "real-time operating system predictable response time constraints "
                "correctness depends when result produced",
                "hard real-time system critical deadlines soft real-time occasional "
                "deadline misses",
            ]
        )
    elif references_os:
        expansions.append(
            "operating system definition hardware services application programs "
            "process management memory management file management device "
            "management security"
        )

        if asks_about_functions:
            expansions.extend(
                [
                    "operating system process management processes threads tasks "
                    "ready running blocked context switch",
                    "operating system memory management memory allocation virtual "
                    "memory paging page tables frames TLB page faults",
                    "operating system CPU scheduling scheduling criteria selects "
                    "ready task",
                    "operating system interprocess communication IPC shared memory "
                    "message queues mailboxes pipes signals event flags",
                ]
            )

    return expansions


def is_list_request(question: str) -> bool:
    return bool(_terms(question).intersection(_LIST_REQUEST_TERMS))


def _is_bullet_item(document: Document) -> bool:
    first_line = next(
        (line.strip() for line in document.page_content.splitlines() if line.strip()),
        "",
    )
    return bool(re.match(r"^(?:[-*•▪◦\ufffd])\s+\S", first_line))


def _first_paragraph(document: Document) -> Document:
    content = re.split(r"\n\s*\n", document.page_content.strip(), maxsplit=1)[0]
    return Document(page_content=content, metadata=document.metadata)


def _select_context_documents(
    question: str, documents: list[Document]
) -> list[Document]:
    if not documents:
        return []

    question_terms = _terms(question) - _QUESTION_STOP_WORDS
    document_terms = [_terms(document.page_content) for document in documents]
    coverable_terms = question_terms.intersection(
        set().union(*document_terms)
    )
    if not coverable_terms:
        return documents[:1]

    selected: list[Document] = []
    covered_terms: set[str] = set()
    remaining = list(range(len(documents)))
    while remaining and not coverable_terms.issubset(covered_terms):
        best_index = max(
            remaining,
            key=lambda index: (
                len(document_terms[index].intersection(coverable_terms) - covered_terms),
                -index,
            ),
        )
        new_terms = document_terms[best_index].intersection(coverable_terms) - covered_terms
        if not new_terms:
            break
        selected.append(documents[best_index])
        covered_terms.update(new_terms)
        remaining.remove(best_index)

    return selected or documents[:1]


def _relevant_documents(
    matches: list[tuple[Document, float]],
    document_id: str,
    relevance_threshold: float,
) -> list[Document]:
    ranked_matches = sorted(
        enumerate(matches),
        key=lambda item: item[1][1] if math.isfinite(item[1][1]) else float("-inf"),
        reverse=True,
    )
    candidates: list[Document] = []
    seen_chunks: set[tuple[str, int | None]] = set()
    for _, (document, score) in ranked_matches:
        if not math.isfinite(score) or score < relevance_threshold:
            continue
        if document.metadata.get("document_id") != document_id:
            continue

        content = " ".join(document.page_content.split())
        if not content:
            continue
        page = document.metadata.get("page")
        page_number = page if isinstance(page, int) and not isinstance(page, bool) else None
        fingerprint = (content.casefold(), page_number)
        if fingerprint in seen_chunks:
            continue
        seen_chunks.add(fingerprint)
        candidates.append(document)
    return candidates


def _correct_query_variants(question: str, documents: list[Document]) -> list[str]:
    vocabulary = {
        term
        for document in documents
        for term in _terms(document.page_content)
    }
    corrections = []
    for match in _TOKEN_PATTERN.finditer(question):
        term = match.group().casefold()
        if len(term) < 6 or term in _TYPO_STOP_WORDS or term in vocabulary:
            continue
        candidates = get_close_matches(term, sorted(vocabulary), n=2, cutoff=0.84)
        if candidates:
            corrections.append((match.start(), match.end(), candidates))

    variants = []
    choice_sets = [correction[2] for correction in corrections]
    for replacements in islice(product(*choice_sets), 4):
        corrected = question
        for correction, replacement in reversed(
            list(zip(corrections, replacements))
        ):
            start, end, _ = correction
            corrected = f"{corrected[:start]}{replacement}{corrected[end:]}"
        if corrected.casefold() != question.casefold():
            variants.append(corrected)
    return variants


def retrieve_relevant_documents_with_query(
    vector_store,
    question: str,
    document_id: str,
    *,
    k: int,
    relevance_threshold: float,
) -> tuple[list[Document], str]:
    if not document_id:
        return [], question
    if k <= 0:
        raise ValueError("k must be greater than zero.")
    if not math.isfinite(relevance_threshold) or not 0.0 <= relevance_threshold <= 1.0:
        raise ValueError("relevance_threshold must be between 0 and 1.")

    document_filter = {"document_id": document_id}
    matches = vector_store.similarity_search_with_relevance_scores(
        question,
        k=k,
        filter=document_filter,
    )
    query_expansions = _document_query_expansions(question)
    expanded_k = max(k, 5)
    for expanded_query in query_expansions:
        matches.extend(
            vector_store.similarity_search_with_relevance_scores(
                expanded_query,
                k=expanded_k,
                filter=document_filter,
            )
        )

    candidates = _relevant_documents(matches, document_id, relevance_threshold)
    effective_question = question
    if not candidates:
        corrected_questions = _correct_query_variants(
            question,
            [document for document, _ in matches],
        )
        best_match = None
        for corrected_question in corrected_questions:
            corrected_matches = vector_store.similarity_search_with_relevance_scores(
                corrected_question,
                k=k,
                filter={"document_id": document_id},
            )
            corrected_candidates = _relevant_documents(
                corrected_matches, document_id, relevance_threshold
            )
            best_score = max(
                (
                    score
                    for _, score in corrected_matches
                    if math.isfinite(score)
                ),
                default=float("-inf"),
            )
            if corrected_candidates and (
                best_match is None or best_score > best_match[0]
            ):
                best_match = (
                    best_score,
                    corrected_question,
                    corrected_matches,
                    corrected_candidates,
                )
        if best_match is not None:
            _, effective_question, matches, candidates = best_match
    expanded_for_list = False

    if candidates and is_list_request(question):
        anchor_page = candidates[0].metadata.get("page")
        if isinstance(anchor_page, int) and not isinstance(anchor_page, bool):
            page_filter = {
                "$and": [
                    {"document_id": document_id},
                    {"page": anchor_page},
                ]
            }
            page_metadata = vector_store.get(
                where=page_filter,
                include=["metadatas"],
            )["metadatas"]
            if page_metadata:
                page_matches = vector_store.similarity_search_with_relevance_scores(
                    question,
                    k=len(page_metadata),
                    filter=page_filter,
                )
                page_candidates = _relevant_documents(
                    page_matches,
                    document_id,
                    relevance_threshold,
                )
                if page_candidates:
                    continuation_candidates = [
                        _first_paragraph(document)
                        for document in candidates
                        if (
                            isinstance(document.metadata.get("page"), int)
                            and not isinstance(document.metadata.get("page"), bool)
                            and document.metadata["page"] > anchor_page
                            and _is_bullet_item(document)
                        )
                    ]
                    candidates = page_candidates + continuation_candidates
                    expanded_for_list = True

    selected = (
        candidates
        if expanded_for_list
        else _select_context_documents(
            " ".join([effective_question, *query_expansions]),
            candidates,
        )
    )

    logger.info(
        "Selected %d of %d retrieved chunks at relevance threshold %.2f.",
        len(selected),
        len(matches),
        relevance_threshold,
    )
    return selected, effective_question


def retrieve_relevant_documents(
    vector_store,
    question: str,
    document_id: str,
    *,
    k: int,
    relevance_threshold: float,
) -> list[Document]:
    documents, _ = retrieve_relevant_documents_with_query(
        vector_store,
        question,
        document_id,
        k=k,
        relevance_threshold=relevance_threshold,
    )
    return documents


def _is_heading_only(document: Document) -> bool:
    text = document.page_content
    return (
        len(_TOKEN_PATTERN.findall(text)) <= 20
        and not any(character.islower() for character in text)
    )


def retrieve_document_summary_documents(
    vector_store,
    document_id: str,
    *,
    max_chunks: int = 40,
) -> list[Document]:
    if not document_id:
        return []
    if max_chunks <= 0:
        raise ValueError("max_chunks must be greater than zero.")

    result = vector_store.get(
        where={"document_id": document_id},
        include=["documents", "metadatas"],
    )
    documents = [
        Document(page_content=text, metadata=metadata or {})
        for text, metadata in zip(result["documents"], result["metadatas"])
        if isinstance(text, str) and text.strip()
    ]
    documents = [document for document in documents if not _is_heading_only(document)]
    documents = [
        document
        for _, document in sorted(
            enumerate(documents),
            key=lambda item: (
                item[1].metadata.get("page")
                if isinstance(item[1].metadata.get("page"), int)
                and not isinstance(item[1].metadata.get("page"), bool)
                else -1,
                item[0],
            ),
        )
    ]
    if len(documents) <= max_chunks:
        return documents
    if max_chunks == 1:
        return [documents[0]]

    sample_indexes = {
        round(index * (len(documents) - 1) / (max_chunks - 1))
        for index in range(max_chunks)
    }
    return [document for index, document in enumerate(documents) if index in sample_indexes]
