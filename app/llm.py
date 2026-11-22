from functools import cache
from typing import TypeVar

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import BaseModel

from app.config import settings
from app.privacy import redact_identifiers

Schema = TypeVar("Schema", bound=BaseModel)


@cache
def chat_model() -> ChatOpenAI:
    return ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key or None)


@cache
def embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=settings.openai_embedding_model, api_key=settings.openai_api_key or None
    )


def ask(schema: type[Schema], instructions: str, content: str) -> Schema:
    """지시문과 입력을 주고 schema 형식의 구조화된 응답을 받는다."""
    model = chat_model().with_structured_output(schema)
    return model.invoke([("system", instructions), ("human", redact_identifiers(content))])
