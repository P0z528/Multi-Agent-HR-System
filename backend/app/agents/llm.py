"""Wrapper komunikacyjny dla lokalnego serwera Ollama (LangChain).

Wszystkie agenty korzystają wyłącznie z lokalnego serwera Ollama, a nazwa modelu,
adres serwera, okno kontekstu i timeout są pobierane z konfiguracji środowiska
(`app.config`), co pozwala na bezkodową podmianę modelu.
"""

from __future__ import annotations

from typing import Any, TypeVar

from langchain_core.runnables import Runnable, RunnableLambda
from langchain_ollama import ChatOllama
from pydantic import BaseModel

from app.config import (
    ollama_base_url,
    ollama_model,
    ollama_num_ctx,
    ollama_timeout_seconds,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def _strict_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """Buduje schemat JSON ze wszystkimi polami w `required` dla dekodowania Ollamy.

    Pydantic pomija w `required` pola z wartościami domyślnymi, przez co gramatyka
    structured output w Ollamie potrafi opuszczać całe sekcje (np. `skills` lub
    `experience`). Wymuszenie obecności wszystkich kluczy gwarantuje pełną ekstrakcję,
    przy zachowaniu dopuszczalnych wartości `null` i pustych list.
    """
    raw_schema = schema.model_json_schema()

    def _enforce_required(node: Any) -> None:
        if isinstance(node, dict):
            props = node.get("properties")
            if isinstance(props, dict):
                node["required"] = list(props.keys())
            for value in node.values():
                _enforce_required(value)
        elif isinstance(node, list):
            for item in node:
                _enforce_required(item)

    _enforce_required(raw_schema)
    return raw_schema


def get_chat_model(
    temperature: float = 0.0,
    *,
    model: str | None = None,
    base_url: str | None = None,
    num_ctx: int | None = None,
    timeout: float | None = None,
) -> ChatOllama:
    """Tworzy klienta ChatOllama skonfigurowanego zmiennymi środowiskowymi.

    Parametry `model`, `base_url`, `num_ctx` i `timeout` można opcjonalnie nadpisać
    (np. podczas benchmarków modeli); domyślnie są odczytywane z `app.config`.
    """
    resolved_timeout = timeout if timeout is not None else ollama_timeout_seconds()
    return ChatOllama(
        model=model or ollama_model(),
        base_url=(base_url or ollama_base_url()).rstrip("/"),
        temperature=temperature,
        num_ctx=num_ctx if num_ctx is not None else ollama_num_ctx(),
        client_kwargs={"timeout": resolved_timeout},
    )


def get_structured_model(
    schema: type[SchemaT],
    *,
    temperature: float = 0.0,
    model: str | None = None,
    base_url: str | None = None,
    num_ctx: int | None = None,
    timeout: float | None = None,
) -> Runnable[Any, SchemaT]:
    """Zwraca model Ollama wymuszający pełny JSON i walidujący go przez Pydantic."""
    chat_model = get_chat_model(
        temperature=temperature,
        model=model,
        base_url=base_url,
        num_ctx=num_ctx,
        timeout=timeout,
    )
    strict_schema = _strict_json_schema(schema)
    return chat_model.with_structured_output(
        strict_schema,
        method="json_schema",
    ) | RunnableLambda(schema.model_validate)
