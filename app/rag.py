from dataclasses import dataclass
from typing import Any

import boto3

from app.bedrock_client import BedrockClaudeClient
from app.config import Settings


@dataclass(frozen=True)
class RetrievedChunk:
    index: int
    text: str
    source: str
    score: float | None


@dataclass(frozen=True)
class RagResult:
    question: str
    answer: str
    chunks: list[RetrievedChunk]


class BedrockKnowledgeBaseRetriever:
    """Uses Bedrock Knowledge Base Retrieve API, not retrieve_and_generate."""

    def __init__(self, settings: Settings) -> None:
        if not settings.bedrock_kb_id:
            raise ValueError("BEDROCK_KB_ID must be configured")

        self.knowledge_base_id = settings.bedrock_kb_id
        self.client = boto3.client(
            "bedrock-agent-runtime",
            region_name=settings.aws_region,
        )

    def retrieve(self, question: str, top_k: int) -> list[RetrievedChunk]:
        response = self.client.retrieve(
            knowledgeBaseId=self.knowledge_base_id,
            retrievalQuery={"text": question},
            retrievalConfiguration={
                "vectorSearchConfiguration": {
                    "numberOfResults": top_k,
                }
            },
        )

        chunks: list[RetrievedChunk] = []
        for index, item in enumerate(response.get("retrievalResults", []), start=1):
            chunks.append(
                RetrievedChunk(
                    index=index,
                    text=item.get("content", {}).get("text", "").strip(),
                    source=_source_from_location(item.get("location", {})),
                    score=item.get("score"),
                )
            )

        return chunks


class RagAnswerer:
    def __init__(
        self,
        retriever: BedrockKnowledgeBaseRetriever,
        generator: BedrockClaudeClient,
    ) -> None:
        self.retriever = retriever
        self.generator = generator

    def answer(self, question: str, level: str = "L1") -> RagResult:
        normalized_level = level.upper()
        top_k = 10 if normalized_level == "L2" else 5

        chunks = self.retriever.retrieve(question=question, top_k=top_k)
        prompt = build_prompt(
            question=question,
            chunks=chunks,
            level=normalized_level,
        )
        answer = self.generator.generate(prompt)

        return RagResult(question=question, answer=answer, chunks=chunks)


def build_prompt(question: str, chunks: list[RetrievedChunk], level: str) -> str:
    context = "\n\n".join(
        (
            f"[Source {chunk.index}]\n"
            f"Document: {chunk.source}\n"
            f"Text: {chunk.text}"
        )
        for chunk in chunks
    )

    base_rules = """
You are a RAG assistant for a student AWS Bedrock project.
Answer only from the retrieved context below.
Do not invent facts that are not supported by the context.
Cite the source document name for every factual claim.
If the context does not contain the answer, say that the retrieved documents do not provide enough information.
""".strip()

    l2_rules = """
Conflict resolution rules for L2:
- Retrieve depth is top_k=10.
- If documents conflict, prefer the newer version/date.
- If a document is marked archived or superseded, do not use it as the main source.
- You may mention archived or superseded documents only to explain why they were not selected.
""".strip()

    rules = base_rules if level == "L1" else f"{base_rules}\n\n{l2_rules}"

    return f"""
{rules}

Question:
{question}

Retrieved context:
{context}

Final answer:
""".strip()


def _source_from_location(location: dict[str, Any]) -> str:
    if "s3Location" in location:
        return location["s3Location"].get("uri", "unknown-s3-document")
    if "webLocation" in location:
        return location["webLocation"].get("url", "unknown-web-document")
    if "confluenceLocation" in location:
        return location["confluenceLocation"].get("url", "unknown-confluence-document")
    if "sharePointLocation" in location:
        return location["sharePointLocation"].get("url", "unknown-sharepoint-document")
    return "unknown-document"
