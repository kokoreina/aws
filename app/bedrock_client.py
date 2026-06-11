import json

import boto3

from app.config import Settings


class BedrockClaudeClient:
    """Small wrapper around Amazon Bedrock Runtime for Claude chat calls."""

    def __init__(self, settings: Settings) -> None:
        if not settings.bedrock_model_id:
            raise ValueError("BEDROCK_MODEL_ID must be configured")

        self.model_id = settings.bedrock_model_id
        self.client = boto3.client("bedrock-runtime", region_name=settings.aws_region)

    def generate(self, prompt: str, max_tokens: int = 800) -> str:
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "text", "text": prompt}],
                }
            ],
        }

        response = self.client.invoke_model(
            modelId=self.model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )
        payload = json.loads(response["body"].read())

        return "".join(
            item.get("text", "")
            for item in payload.get("content", [])
            if item.get("type") == "text"
        ).strip()
