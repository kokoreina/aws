import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

import requests


BLOCKED_SQL_WORDS = {
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "replace",
    "truncate",
    "attach",
    "detach",
    "vacuum",
    "pragma",
}


def query_database(
    sql: str,
    sqlite_db_path: str | None = None,
) -> list[dict[str, Any]]:
    """Run a read-only SQLite query for structured business data."""
    sqlite_db_path = sqlite_db_path or os.getenv(
        "SQLITE_DB_PATH",
        "./data_package/scripts/geekbrain.db",
    )
    cleaned_sql = sql.strip()
    lowered_sql = cleaned_sql.lower()

    if not lowered_sql.startswith("select"):
        raise ValueError("Only SELECT statements are allowed")
    if ";" in cleaned_sql.rstrip(";"):
        raise ValueError("Only one SELECT statement is allowed")
    if any(re.search(rf"\b{word}\b", lowered_sql) for word in BLOCKED_SQL_WORDS):
        raise ValueError("Write or schema-changing SQL is blocked")

    db_path = Path(sqlite_db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {sqlite_db_path}")

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(cleaned_sql).fetchall()
        return [dict(row) for row in rows]


def get_service_metrics(service_name: str, monitoring_api_url: str) -> dict[str, Any]:
    """Call the live monitoring API for service performance metrics."""
    return _get_json(f"{monitoring_api_url.rstrip('/')}/metrics/{service_name}")


def get_service_status(service_name: str, monitoring_api_url: str) -> dict[str, Any]:
    """Call the live monitoring API for current service health."""
    return _get_json(f"{monitoring_api_url.rstrip('/')}/status/{service_name}")


def list_services(monitoring_api_url: str) -> list[str]:
    """Call the monitoring API to list monitored services."""
    return _get_json(f"{monitoring_api_url.rstrip('/')}/services")


def incident_history(
    service_name: str,
    monitoring_api_url: str,
    sqlite_db_path: str,
) -> list[dict[str, Any]]:
    """Prefer the monitoring API incident endpoint, then fall back to SQLite."""
    try:
        return _get_json(f"{monitoring_api_url.rstrip('/')}/incidents/{service_name}")
    except requests.RequestException:
        sql = (
            "SELECT incident_id, service, date, severity, duration_minutes, "
            "root_cause, resolution, team_responsible, reported_by "
            f"FROM incidents WHERE service = '{_escape_sql_text(service_name)}' "
            "ORDER BY date DESC"
        )
        return query_database(sql, sqlite_db_path)


def format_tool_result(result: Any) -> str:
    return json.dumps(result, indent=2, ensure_ascii=False, default=str)


def _get_json(url: str) -> Any:
    response = requests.get(url, timeout=5)
    response.raise_for_status()
    return response.json()


def _escape_sql_text(value: str) -> str:
    return value.replace("'", "''")
