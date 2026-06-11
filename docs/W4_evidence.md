# Section 1 Cover

Project: W4 AI RAG on AWS Bedrock

Student:

Mentor:

Date:

Scope:

- L1 RAG answer with source citation.
- L2 RAG with top_k=10 and conflict resolution.
- L3 tool routing for database and monitoring API.
- L4 session memory for follow-up questions.
![alt text](image.png)
![Cover](images/cover.png)
![alt text](image-1.png)
![alt text](image-2.png)
![alt text](image-3.png)
![alt text](image-4.png)
# Section 2 Architecture Overview

The app runs as a Python CLI. It routes questions to the correct layer:

- RAG path: Bedrock Knowledge Base Retrieve API returns chunks, then Claude on Amazon Bedrock writes the final answer.
- Database path: SQLite structured data answers cost, history, and SLA questions.
- Monitoring path: local Monitoring API answers current status and live metrics.
- Memory path: local JSON stores the last 5 turns by `session_id`; DynamoDB can also store memory when `DYNAMODB_MEMORY_TABLE` is configured.

![Architecture overview](images/architecture.png)

# Section 3 Decision Log

| Decision | Reason | Evidence |
| --- | --- | --- |
| Use Bedrock Knowledge Base Retrieve API before Claude | Keeps retrieval and generation easy to explain separately. | `app/rag.py` |
| Use tool routing for L3 | Structured questions should use structured sources instead of RAG guessing. | `app/main.py`, `app/tools.py` |
| Store L4 memory locally first | Works for local demo without AWS dependency. | `app/memory.py` |
| Enable DynamoDB memory optionally | Matches AWS target architecture while keeping local development simple. | `.env.example` |

# Section 4 Per-Level Evidence

## L1 Evidence

Question:
![alt text](image-5.png)
Expected behavior: answer uses retrieved chunks and cites source documents.

![L1 evidence](images/l1.png)

## L2 Evidence
![alt text](image-6.png)
Question:

Expected behavior: retrieval uses top_k=10; if docs conflict, the answer prefers newer docs and avoids archived/superseded docs as main sources.

![L2 evidence](images/l2.png)

## L3 Evidence

Question:
![alt text](image-7.png)
Expected behavior: app logs `TOOL CALLED`, `TOOL INPUT`, and `TOOL RESULT`, then answers from database or monitoring API.

![L3 evidence](images/l3.png)

## L4 Evidence

Question sequence:

1. What is PaymentGW's current p99 latency?
2. Is that service meeting its SLA targets?
3. Who is their team lead?

Expected behavior: follow-up phrases are resolved from session memory before routing.

![L4 evidence](images/l4.png)

# Section 5 Reflection

What worked:

What was difficult:

What I would improve next:

What I learned about RAG, tools, and memory:
