from app.rag import RagAnswerer
from app.schemas import AskResponse


class RagService:
    def __init__(self, answerer: RagAnswerer) -> None:
        self.answerer = answerer

    def answer_question(self, question: str) -> AskResponse:
        result = self.answerer.answer(question)

        return AskResponse(answer=result.answer, source_count=len(result.chunks))
