import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    aws_region: str
    bedrock_model_id: str
    bedrock_kb_id: str
    monitoring_api_url: str
    sqlite_db_path: str
    memory_store_path: str
    dynamodb_memory_table: str


def load_settings() -> Settings:
    load_dotenv()

    return Settings(
        aws_region=os.getenv("AWS_REGION", "us-east-1"),
        bedrock_model_id=os.getenv("BEDROCK_MODEL_ID", ""),
        bedrock_kb_id=os.getenv("BEDROCK_KB_ID", ""),
        monitoring_api_url=os.getenv("MONITORING_API_URL", "http://localhost:8000"),
        sqlite_db_path=os.getenv(
            "SQLITE_DB_PATH",
            "./data_package/scripts/geekbrain.db",
        ),
        memory_store_path=os.getenv("MEMORY_STORE_PATH", "./memory_store.json"),
        dynamodb_memory_table=os.getenv("DYNAMODB_MEMORY_TABLE", ""),
    )
