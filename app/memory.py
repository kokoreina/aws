import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import Settings


MAX_TURNS = 5


@dataclass(frozen=True)
class MemoryTurn:
    question: str
    resolved_question: str
    answer: str
    route: str
    service_name: str
    created_at: str


class ConversationMemory:
    """Stores the last 5 turns per session in JSON, with optional DynamoDB sync."""

    def __init__(self, settings: Settings) -> None:
        self.local_path = Path(settings.memory_store_path)
        self.table_name = settings.dynamodb_memory_table
        self.dynamodb = None

        if self.table_name:
            self.dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)

    def get_turns(self, session_id: str) -> list[MemoryTurn]:
        item = self._get_from_dynamodb(session_id) if self.dynamodb else None
        raw_turns = item if item is not None else self._read_local().get(session_id, [])
        return [MemoryTurn(**turn) for turn in raw_turns[-MAX_TURNS:]]

    def add_turn(
        self,
        session_id: str,
        question: str,
        resolved_question: str,
        answer: str,
        route: str,
        service_name: str,
    ) -> None:
        turns = self.get_turns(session_id)
        turns.append(
            MemoryTurn(
                question=question,
                resolved_question=resolved_question,
                answer=answer,
                route=route,
                service_name=service_name,
                created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
        )
        trimmed = [asdict(turn) for turn in turns[-MAX_TURNS:]]

        self._write_local_session(session_id, trimmed)
        if self.dynamodb:
            self._put_to_dynamodb(session_id, trimmed)

    def _read_local(self) -> dict[str, list[dict[str, Any]]]:
        if not self.local_path.exists():
            return {}
        with self.local_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _write_local_session(
        self,
        session_id: str,
        turns: list[dict[str, Any]],
    ) -> None:
        data = self._read_local()
        data[session_id] = turns
        self.local_path.parent.mkdir(parents=True, exist_ok=True)
        with self.local_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _get_from_dynamodb(self, session_id: str) -> list[dict[str, Any]] | None:
        try:
            table = self.dynamodb.Table(self.table_name)
            response = table.get_item(Key={"session_id": session_id})
            item = response.get("Item")
            return item.get("turns", []) if item else None
        except (BotoCoreError, ClientError):
            return None

    def _put_to_dynamodb(
        self,
        session_id: str,
        turns: list[dict[str, Any]],
    ) -> None:
        try:
            table = self.dynamodb.Table(self.table_name)
            table.put_item(Item={"session_id": session_id, "turns": turns})
        except (BotoCoreError, ClientError):
            return
