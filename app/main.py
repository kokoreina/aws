import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bedrock_client import BedrockClaudeClient
from app.config import Settings, load_settings
from app.local_rag import LocalRagAnswerer
from app.memory import ConversationMemory, MemoryTurn
from app.rag import BedrockKnowledgeBaseRetriever, RagAnswerer, RagResult
from app.tools import (
    format_tool_result,
    get_service_metrics,
    get_service_status,
    incident_history,
    list_services,
    query_database,
)


DEMO_QUESTIONS = [
    "Who is the Team Platform lead?",
    "What is PaymentGW's API rate limit?",
]

L3_DEMO_QUESTIONS = [
    "What was PaymentGW's total infrastructure cost in Q1 2026?",
    "What is PaymentGW's current p99 latency?",
    "Is NotificationSvc meeting its SLA targets?",
]

L4_DEMO_QUESTIONS = [
    "What is PaymentGW's current p99 latency?",
    "Is that service meeting its SLA targets?",
    "Who is their team lead?",
]

KNOWN_SERVICES = [
    "PaymentGW",
    "OrderSvc",
    "AuthSvc",
    "NotificationSvc",
    "ReportingSvc",
    "FraudDetector",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="W4 AI RAG CLI")
    parser.add_argument(
        "--level",
        choices=["L1", "L2", "L3", "L4"],
        default="L1",
        help="L1/L2 use RAG. L3 routes tools. L4 adds session memory.",
    )
    parser.add_argument(
        "--session-id",
        default="default",
        help="Conversation session id for L4 memory.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run demo questions for the selected level.",
    )
    args = parser.parse_args()

    settings = load_settings()
    memory = ConversationMemory(settings) if args.level == "L4" else None
    if args.level == "L4":
        questions = L4_DEMO_QUESTIONS
    elif args.level == "L3":
        questions = L3_DEMO_QUESTIONS
    else:
        questions = DEMO_QUESTIONS

    if args.demo:
        for question in questions:
            handle_question(
                question=question,
                level=args.level,
                settings=settings,
                session_id=args.session_id,
                memory=memory,
            )
        return

    print("W4 AI RAG CLI. Type 'exit' to quit.")
    while True:
        question = input("\nQuestion: ").strip()
        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue

        handle_question(
            question=question,
            level=args.level,
            settings=settings,
            session_id=args.session_id,
            memory=memory,
        )


def handle_question(
    question: str,
    level: str,
    settings: Settings,
    session_id: str,
    memory: ConversationMemory | None,
) -> None:
    history = memory.get_turns(session_id) if memory else []
    resolved_question = resolve_follow_up(question, history) if level == "L4" else question
    route = route_question(resolved_question) if level in {"L3", "L4"} else "rag"
    answer = ""

    if route == "database":
        answer = answer_with_database(resolved_question, settings)
        print_final_answer(question, answer, resolved_question)

    elif route == "monitoring":
        answer = answer_with_monitoring(resolved_question, settings)
        print_final_answer(question, answer, resolved_question)

    else:
        result = answer_with_rag(
            question=resolved_question,
            level=level,
            settings=settings,
        )
        answer = result.answer
        print_rag_result(result, original_question=question)

    if memory:
        memory.add_turn(
            session_id=session_id,
            question=question,
            resolved_question=resolved_question,
            answer=answer,
            route=route,
            service_name=extract_service_name(resolved_question),
        )


def route_question(question: str) -> str:
    text = question.lower()

    monitoring_words = ["current", "now", "live", "status", "latency hiện tại", "latency hien tai"]
    database_words = ["cost", "history", "sla"]
    rag_words = ["policy", "team", "docs", "document", "api rate limit"]

    if any(word in text for word in monitoring_words):
        return "monitoring"
    if any(word in text for word in database_words):
        return "database"
    if any(word in text for word in rag_words):
        return "rag"
    return "rag"


def resolve_follow_up(question: str, history: list[MemoryTurn]) -> str:
    if not history:
        return question

    service = last_service(history)
    if not service:
        return question

    resolved = question
    replacements = {
        r"\bthat service\b": service,
        r"\btheir team\b": f"{service}'s team",
    }
    for pattern, replacement in replacements.items():
        resolved = re.sub(pattern, replacement, resolved, flags=re.IGNORECASE)
    if service.lower() not in resolved.lower():
        resolved = re.sub(r"\bits\b", f"{service}'s", resolved, flags=re.IGNORECASE)

    if resolved != question:
        print("\n=== Memory resolution ===")
        print(f"original={question}")
        print(f"resolved={resolved}")

    return resolved


def last_service(history: list[MemoryTurn]) -> str:
    for turn in reversed(history):
        if turn.service_name:
            return turn.service_name
        service = extract_service_name(turn.resolved_question)
        if service:
            return service
    return ""


def answer_with_database(question: str, settings: Settings) -> str:
    service = extract_service_name(question)
    text = question.lower()

    if "incident" in text or "history" in text:
        result = call_tool(
            "incident_history",
            {"service_name": service},
            lambda: incident_history(
                service_name=service,
                monitoring_api_url=settings.monitoring_api_url,
                sqlite_db_path=settings.sqlite_db_path,
            ),
        )
        return summarize_incidents(service, result)

    if "sla" in text:
        sql = (
            "SELECT s.service, s.metric, s.target, s.measurement_window, "
            "m.date, m.latency_p99_ms, m.error_rate_percent, m.availability_percent "
            "FROM sla_targets s "
            "LEFT JOIN daily_metrics m ON m.service = s.service "
            f"WHERE s.service = '{escape_sql_text(service)}' "
            "AND m.date = (SELECT MAX(date) FROM daily_metrics WHERE service = s.service) "
            "ORDER BY s.metric"
        )
        rows = call_tool(
            "query_database",
            {"sql": sql},
            lambda: query_database(sql, settings.sqlite_db_path),
        )
        return summarize_sla(service, rows)

    sql = build_cost_sql(question, service)
    rows = call_tool(
        "query_database",
        {"sql": sql},
        lambda: query_database(sql, settings.sqlite_db_path),
    )
    return summarize_cost(service, rows)


def answer_with_monitoring(question: str, settings: Settings) -> str:
    service = extract_service_name(question)
    text = question.lower()

    if "service" in text and not service:
        result = call_tool(
            "list_services",
            {},
            lambda: list_services(settings.monitoring_api_url),
        )
        return "Monitored services: " + ", ".join(result)

    if any(word in text for word in ["latency", "metric", "p99", "p95", "p50"]):
        metrics = call_tool(
            "get_service_metrics",
            {"service_name": service},
            lambda: get_service_metrics(service, settings.monitoring_api_url),
        )
        return summarize_metrics(metrics)

    status = call_tool(
        "get_service_status",
        {"service_name": service},
        lambda: get_service_status(service, settings.monitoring_api_url),
    )
    return summarize_status(status)


def build_cost_sql(question: str, service: str) -> str:
    months = months_from_question(question)
    if months:
        month_list = ", ".join(f"'{month}'" for month in months)
        return (
            "SELECT service, SUM(total_cost) AS total_infrastructure_cost "
            "FROM monthly_costs "
            f"WHERE service = '{escape_sql_text(service)}' AND month IN ({month_list}) "
            "GROUP BY service"
        )

    return (
        "SELECT service, month, total_cost "
        "FROM monthly_costs "
        f"WHERE service = '{escape_sql_text(service)}' "
        "ORDER BY month"
    )


def months_from_question(question: str) -> list[str]:
    text = question.lower()
    year_match = re.search(r"\b(20\d{2})\b", text)
    year = year_match.group(1) if year_match else "2026"

    quarters = {
        "q1": ["01", "02", "03"],
        "q2": ["04", "05", "06"],
        "q3": ["07", "08", "09"],
        "q4": ["10", "11", "12"],
    }
    for quarter, month_numbers in quarters.items():
        if quarter in text:
            return [f"{year}-{month}" for month in month_numbers]

    month_match = re.search(r"\b(20\d{2}-\d{2})\b", text)
    return [month_match.group(1)] if month_match else []


def extract_service_name(question: str) -> str:
    lowered_question = question.lower()
    for service in KNOWN_SERVICES:
        if service.lower() in lowered_question:
            return service
    return ""


def call_tool(name: str, tool_input: dict[str, Any], fn: Any) -> Any:
    print(f"\nTOOL CALLED: {name}")
    print("TOOL INPUT:")
    print(json.dumps(tool_input, indent=2, ensure_ascii=False))
    result = fn()
    print("TOOL RESULT:")
    print(format_tool_result(result))
    return result


def summarize_cost(service: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return f"No cost data was found for {service}."
    if "total_infrastructure_cost" in rows[0]:
        amount = rows[0]["total_infrastructure_cost"]
        return f"{service}'s total infrastructure cost was {amount:.2f} for the requested period."
    return "Cost rows returned:\n" + format_tool_result(rows)


def summarize_metrics(metrics: dict[str, Any]) -> str:
    service = metrics.get("service", "the service")
    latency = metrics.get("latency_ms", {})
    p99 = latency.get("p99")
    timestamp = metrics.get("timestamp", "unknown time")
    return f"{service}'s current p99 latency is {p99} ms as of {timestamp}."


def summarize_status(status: dict[str, Any]) -> str:
    service = status.get("service", "The service")
    state = status.get("status", "unknown")
    alerts = status.get("active_alerts", [])
    alert_text = "none" if not alerts else ", ".join(alerts)
    return f"{service} is currently {state}. Active alerts: {alert_text}."


def summarize_sla(service: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return f"No SLA data was found for {service}."

    evaluations = []
    for row in rows:
        metric = row["metric"]
        target = row["target"]
        actual = actual_value_for_metric(row, metric)
        if actual is None:
            evaluations.append(f"{metric}: no matching measurement found")
            continue
        passed = metric_passes(metric, actual, target)
        verdict = "meets" if passed else "does not meet"
        evaluations.append(f"{metric}: actual {actual}, target {target} -> {verdict}")

    overall = "meeting" if all("-> meets" in item for item in evaluations) else "not meeting"
    return f"{service} is {overall} its SLA targets. " + "; ".join(evaluations)


def summarize_incidents(service: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return f"No incident history was found for {service}."
    return f"{service} has {len(rows)} incident record(s):\n{format_tool_result(rows)}"


def actual_value_for_metric(row: dict[str, Any], metric: str) -> float | None:
    normalized = metric.lower()
    if "latency" in normalized or "p99" in normalized:
        return row.get("latency_p99_ms")
    if "error" in normalized:
        return row.get("error_rate_percent")
    if "availability" in normalized or "uptime" in normalized:
        return row.get("availability_percent")
    return None


def metric_passes(metric: str, actual: float, target: float) -> bool:
    normalized = metric.lower()
    if "error" in normalized or "latency" in normalized or "p99" in normalized:
        return actual <= target
    return actual >= target


def build_rag_answerer(settings: Settings) -> RagAnswerer:
    return RagAnswerer(
        retriever=BedrockKnowledgeBaseRetriever(settings),
        generator=BedrockClaudeClient(settings),
    )


def answer_with_rag(question: str, level: str, settings: Settings) -> RagResult:
    rag_level = "L2" if level == "L4" else level

    if settings.bedrock_kb_id and settings.bedrock_model_id:
        try:
            return build_rag_answerer(settings).answer(question=question, level=rag_level)
        except Exception as exc:
            print("\nLOCAL RAG FALLBACK ENABLED")
            print(f"reason={type(exc).__name__}: {exc}")

    return LocalRagAnswerer().answer(question=question, level=rag_level)


def print_rag_result(
    result: RagResult,
    original_question: str | None = None,
) -> None:
    print("\nQUESTION")
    print(original_question or result.question)
    if original_question and original_question != result.question:
        print("\nRESOLVED QUESTION")
        print(result.question)

    print("\nRETRIEVED SOURCES")
    for source in sorted({chunk.source for chunk in result.chunks}):
        print(f"- {source}")

    print("\nRETRIEVED CHUNKS")
    for chunk in result.chunks:
        score = "n/a" if chunk.score is None else f"{chunk.score:.4f}"
        preview = chunk.text.replace("\n", " ")[:500]
        print(f"[{chunk.index}] score={score}")
        print(f"source={chunk.source}")
        print(f"text={preview}")

    print("\nFINAL ANSWER")
    print(result.answer)


def print_final_answer(
    question: str,
    answer: str,
    resolved_question: str | None = None,
) -> None:
    print("\n=== User question ===")
    print(question)
    if resolved_question and resolved_question != question:
        print("\n=== Resolved question ===")
        print(resolved_question)
    print("\n=== Final answer ===")
    print(answer)


def escape_sql_text(value: str) -> str:
    return value.replace("'", "''")


if __name__ == "__main__":
    main()
