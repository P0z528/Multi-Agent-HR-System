"""Testy jednostkowe wrappera lokalnego serwera Ollama (`app.agents.llm`)."""

from langchain_core.runnables import RunnableLambda
from langchain_ollama import ChatOllama

from app.agents.llm import _strict_json_schema, get_chat_model, get_structured_model
from app.agents.schemas import ParsedCV


def test_get_chat_model_reads_configuration_from_env(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")
    monkeypatch.setenv("OLLAMA_NUM_CTX", "8192")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "90")

    llm = get_chat_model(temperature=0.2)

    assert isinstance(llm, ChatOllama)
    assert llm.model == "llama3.1:8b"
    assert llm.base_url == "http://127.0.0.1:11434"
    assert llm.temperature == 0.2
    assert llm.num_ctx == 8192
    assert llm.client_kwargs == {"timeout": 90.0}


def test_get_chat_model_uses_defaults_and_allows_overrides(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_NUM_CTX", raising=False)
    monkeypatch.delenv("OLLAMA_TIMEOUT_SECONDS", raising=False)

    default_llm = get_chat_model()
    assert default_llm.model == "qwen2.5:7b"
    assert default_llm.base_url == "http://ollama:11434"
    assert default_llm.temperature == 0.0
    assert default_llm.num_ctx == 4096
    assert default_llm.client_kwargs == {"timeout": 120.0}

    override_llm = get_chat_model(
        model="mistral:7b",
        base_url="http://host.docker.internal:11434/",
        num_ctx=2048,
        timeout=45.0,
    )
    assert override_llm.model == "mistral:7b"
    assert override_llm.base_url == "http://host.docker.internal:11434"
    assert override_llm.num_ctx == 2048
    assert override_llm.client_kwargs == {"timeout": 45.0}


def test_strict_json_schema_marks_all_nested_fields_required():
    strict = _strict_json_schema(ParsedCV)

    assert set(strict["required"]) == set(strict["properties"].keys())
    for definition in strict.get("$defs", {}).values():
        if "properties" in definition:
            assert set(definition["required"]) == set(definition["properties"].keys())


def test_get_structured_model_uses_strict_json_schema_and_validates(monkeypatch):
    captured: dict[str, object] = {}

    class DummyChatModel:
        def with_structured_output(self, schema, **kwargs):
            captured["schema"] = schema
            captured["kwargs"] = kwargs
            return RunnableLambda(lambda _: {"full_name": "Jan Kowalski", "skills": ["Python"]})

    monkeypatch.setattr("app.agents.llm.get_chat_model", lambda **kwargs: DummyChatModel())

    runnable = get_structured_model(ParsedCV, temperature=0.1, model="qwen2.5:7b")
    result = runnable.invoke("tekst cv")

    assert isinstance(result, ParsedCV)
    assert result.full_name == "Jan Kowalski"
    assert result.skills == ["Python"]
    assert isinstance(captured["schema"], dict)
    assert "skills" in captured["schema"]["required"]
    assert captured["kwargs"] == {"method": "json_schema"}
