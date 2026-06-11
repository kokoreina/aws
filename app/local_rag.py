import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.rag import RagResult, RetrievedChunk


STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "for",
    "in",
    "is",
    "of",
    "on",
    "or",
    "per",
    "the",
    "to",
    "what",
    "who",
    "with",
}


@dataclass(frozen=True)
class LocalChunk:
    text: str
    source: str
    metadata: dict[str, str]
    score: float


class LocalRagAnswerer:
    """Local keyword RAG fallback for demos when Bedrock KB sync hits quota."""

    def __init__(self, knowledge_base_dir: str = "data_package/knowledge_base") -> None:
        self.knowledge_base_dir = Path(knowledge_base_dir)
        self.chunks = self._load_chunks()

    def answer(self, question: str, level: str = "L1") -> RagResult:
        normalized_level = level.upper()
        top_k = 10 if normalized_level == "L2" else 5
        local_chunks = self.retrieve(question=question, top_k=top_k)
        answer = self._answer_from_chunks(question, local_chunks, normalized_level)

        chunks = [
            RetrievedChunk(
                index=index,
                text=chunk.text,
                source=chunk.source,
                score=chunk.score,
            )
            for index, chunk in enumerate(local_chunks, start=1)
        ]
        return RagResult(question=question, answer=answer, chunks=chunks)

    def retrieve(self, question: str, top_k: int) -> list[LocalChunk]:
        query_terms = _tokens(question)
        scored = []

        for chunk in self.chunks:
            chunk_terms = _tokens(f"{chunk.source} {chunk.text} {' '.join(chunk.metadata.values())}")
            overlap = query_terms.intersection(chunk_terms)
            score = float(len(overlap))

            lowered_question = question.lower()
            lowered_chunk = chunk.text.lower()
            lowered_source = chunk.source.lower()

            if "paymentgw" in lowered_question and "paymentgw" in lowered_source:
                score += 3
            if "api" in lowered_question and "api" in lowered_source:
                score += 2
            if "rate limit" in lowered_question and "rate limit" in lowered_chunk:
                score += 5
            if "team platform" in lowered_question and "team_platform" in lowered_source:
                score += 5
            if "lead" in lowered_question and "lead" in lowered_chunk:
                score += 3

            if score > 0:
                scored.append(
                    LocalChunk(
                        text=chunk.text,
                        source=chunk.source,
                        metadata=chunk.metadata,
                        score=score,
                    )
                )

        scored.sort(key=lambda chunk: (chunk.score, _document_priority(chunk)), reverse=True)
        return scored[:top_k]

    def _load_chunks(self) -> list[LocalChunk]:
        chunks: list[LocalChunk] = []
        for path in sorted(self.knowledge_base_dir.glob("*.md")):
            raw_text = path.read_text(encoding="utf-8")
            metadata, body = _split_frontmatter(raw_text)
            for text in _chunk_markdown(body):
                chunks.append(
                    LocalChunk(
                        text=text,
                        source=path.name,
                        metadata=metadata,
                        score=0,
                    )
                )
        return chunks

    def _answer_from_chunks(
        self,
        question: str,
        chunks: list[LocalChunk],
        level: str,
    ) -> str:
        lowered_question = question.lower()

        if "lead" in lowered_question:
            lead = _extract_lead(chunks)
            if lead:
                return f"{lead['name']} is the Team Platform lead. Source: {lead['source']}."

        if "rate limit" in lowered_question:
            limits = _extract_rate_limits(chunks)
            selected = _select_current_limit(limits)
            if selected:
                answer = (
                    f"The current PaymentGW API rate limit is {selected['limit']} "
                    f"requests/min. Source: {selected['source']}."
                )
                archived = [
                    item
                    for item in limits
                    if item["source"] != selected["source"]
                    and _is_archived(item["source"], item["metadata"])
                ]
                if level == "L2" and archived:
                    notes = ", ".join(
                        f"{item['source']} says {item['limit']} requests/min"
                        for item in archived
                    )
                    answer += (
                        f" {notes}, but it is archived/superseded, so the current v2 "
                        "document is preferred."
                    )
                return answer

        if chunks:
            return (
                "The local markdown context contains relevant information, but no "
                f"specific rule extracted a final value. Best source: {chunks[0].source}."
            )

        return "The local markdown knowledge base does not contain enough information."


def _split_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    if not raw_text.startswith("---"):
        return {}, raw_text

    parts = raw_text.split("---", 2)
    if len(parts) < 3:
        return {}, raw_text

    metadata: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip().lower()] = value.strip().strip('"')

    return metadata, parts[2].strip()


def _chunk_markdown(body: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []

    for line in body.splitlines():
        if line.startswith("#") and current:
            blocks.extend(_paragraph_chunks("\n".join(current)))
            current = [line]
        else:
            current.append(line)

    if current:
        blocks.extend(_paragraph_chunks("\n".join(current)))

    return [block for block in blocks if len(block.strip()) >= 20]


def _paragraph_chunks(text: str) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if len(paragraphs) <= 2:
        return ["\n\n".join(paragraphs)] if paragraphs else []
    return paragraphs


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if token not in STOP_WORDS and len(token) > 1
    }


def _document_priority(chunk: LocalChunk) -> float:
    source = chunk.source.lower()
    metadata = {key: value.lower() for key, value in chunk.metadata.items()}
    priority = 0.0

    if metadata.get("status") == "current":
        priority += 6
    if "archived" in source or metadata.get("status") == "archived":
        priority -= 6
    if "v2" in source or metadata.get("version") == "2.0":
        priority += 4
    if "v1" in source or metadata.get("version") == "1.0":
        priority -= 2

    date_value = metadata.get("last_updated") or metadata.get("archived_date") or ""
    date_match = re.search(r"(20\d{2})-(\d{2})-(\d{2})", date_value)
    if date_match:
        year, month, day = (int(part) for part in date_match.groups())
        priority += year + month / 12 + day / 365

    return priority


def _extract_lead(chunks: list[LocalChunk]) -> dict[str, str] | None:
    for chunk in chunks:
        match = re.search(r"\*\*([^*]+)\*\*\s+[^.\n]*Engineering Lead", chunk.text)
        if match:
            return {"name": match.group(1).strip(), "source": chunk.source}
    return None


def _extract_rate_limits(chunks: list[LocalChunk]) -> list[dict[str, Any]]:
    limits: list[dict[str, Any]] = []
    for chunk in chunks:
        for match in re.finditer(r"([\d,]+)\s+requests(?:/|\s+per\s+)min(?:ute)?", chunk.text, re.IGNORECASE):
            limits.append(
                {
                    "limit": int(match.group(1).replace(",", "")),
                    "source": chunk.source,
                    "metadata": chunk.metadata,
                    "priority": _document_priority(chunk),
                }
            )
    return limits


def _select_current_limit(limits: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not limits:
        return None
    return sorted(limits, key=lambda item: item["priority"], reverse=True)[0]


def _is_archived(source: str, metadata: dict[str, str]) -> bool:
    return "archived" in source.lower() or metadata.get("status", "").lower() == "archived"
