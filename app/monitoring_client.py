import requests


class MonitoringClient:
    def __init__(self, api_url: str) -> None:
        self.api_url = api_url.rstrip("/")

    def log_question(self, question: str, answer: str) -> None:
        payload = {"question": question, "answer_length": len(answer)}

        try:
            requests.post(f"{self.api_url}/events", json=payload, timeout=2)
        except requests.RequestException:
            # Monitoring must not break the student demo API.
            return
