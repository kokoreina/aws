# Demo Questions

## L1

Question:

- Who is the Team Platform lead?

Expected behavior:

- Uses Bedrock Knowledge Base retrieval.
- Answers only from retrieved context.
- Cites the source document.

Question:

- What is PaymentGW's API rate limit?

Expected behavior:

- Uses RAG over knowledge base docs.
- Cites the API or service document used as evidence.

## L2

Question:

- What is PaymentGW's API rate limit?

Expected behavior:

- Retrieves top_k=10 chunks.
- If archived and current API docs conflict, prefers the newer/current document.
- Does not use archived or superseded docs as the main source.

Question:

- Which document should we trust for PaymentGW API limits?

Expected behavior:

- Explains conflict resolution using version/date.
- Mentions archived/superseded docs only as secondary context.

## L3

Question:

- What was PaymentGW's total infrastructure cost in Q1 2026?

Expected behavior:

- Routes to `query_database`.
- Logs tool name, input SQL, and result rows.
- Answers from `monthly_costs`.

Question:

- What is PaymentGW's current p99 latency?

Expected behavior:

- Routes to `get_service_metrics`.
- Calls `/metrics/PaymentGW`.
- Answers with current p99 latency from the Monitoring API.

Question:

- Is NotificationSvc meeting its SLA targets?

Expected behavior:

- Routes to `query_database`.
- Compares latest `daily_metrics` with `sla_targets`.
- States which targets pass or fail.

## L4

Question sequence:

1. What is PaymentGW's current p99 latency?
2. Is that service meeting its SLA targets?
3. Who is their team lead?

Expected behavior:

- Stores each turn under the same `session_id`.
- Keeps only the last 5 turns.
- Resolves `that service` to `PaymentGW`.
- Resolves `their team` to `PaymentGW's team`.
- Routes each resolved question to the correct tool or RAG path.
