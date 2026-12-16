"""AI features with the Gemini call mocked out (no network, no key needed)."""

import json

from app.core.config import get_settings
from app.services import ai
from tests.conftest import upload


def test_ai_categorize_applies_valid_assignments_and_creates_rules(client, auth, monkeypatch):
    upload(client, auth)
    captured = {}

    def fake_call(**kwargs):
        captured.update(kwargs)
        return json.dumps(
            {
                "assignments": [
                    {"merchant": "Mystery Vendor 42", "category": "Shopping"},
                    {"merchant": "Not In Request", "category": "Dining"},
                ]
            }
        ), "STOP"

    monkeypatch.setattr(ai, "_call", fake_call)
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    body = client.post("/api/ai/categorize", headers=auth).json()
    assert body == {"reviewed": 1, "categorized": 1, "rules_created": 1}

    enum = captured["schema"]["properties"]["assignments"]["items"]["properties"]["category"]["enum"]
    assert "Shopping" in enum and ai.UNSURE in enum  # the model can only choose the user's own categories
    tx = client.get("/api/transactions", headers=auth, params={"search": "mystery"}).json()["items"][0]
    assert tx["category"]["name"] == "Shopping" and tx["categorized_by"] == "ai"
    assert any(r["pattern"] == "mystery vendor 42" for r in client.get("/api/rules", headers=auth).json())


def test_ai_ask_sends_aggregates_not_raw_descriptions(client, auth, monkeypatch):
    upload(client, auth)
    captured = {}

    def fake_call(**kwargs):
        captured.update(kwargs)
        return "You spent most on **Groceries**.", "STOP"

    monkeypatch.setattr(ai, "_call", fake_call)
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    r = client.post("/api/ai/ask", headers=auth, json={"question": "What did I spend most on?"})
    assert r.status_code == 200 and "Groceries" in r.json()["answer"]
    prompt = captured["prompt"]
    assert "Salary Deposit ACME" not in prompt  # raw descriptions stay on the server


class _FakeModels:
    def __init__(self, result):
        self.result, self.kwargs = result, {}

    def generate_content(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _fake_client(monkeypatch, result):
    from types import SimpleNamespace

    models = _FakeModels(result)
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(ai.genai, "Client", lambda **_: SimpleNamespace(models=models))
    return models


def _response(text, finish="STOP", block_reason=None):
    from types import SimpleNamespace

    from google.genai import types

    return SimpleNamespace(
        text=text,
        prompt_feedback=SimpleNamespace(block_reason=block_reason) if block_reason else None,
        candidates=[SimpleNamespace(finish_reason=types.FinishReason[finish])],
    )


def test_gemini_call_sends_schema_and_system_prompt(monkeypatch):
    models = _fake_client(monkeypatch, _response('{"assignments": []}'))
    text, finish = ai._call("be helpful", "hello", schema={"type": "object"})
    assert (text, finish) == ('{"assignments": []}', "STOP")
    config = models.kwargs["config"]
    assert config.system_instruction == "be helpful"
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == {"type": "object"}
    assert models.kwargs["model"] == get_settings().ai_model


def test_gemini_call_reports_truncation(monkeypatch):
    _fake_client(monkeypatch, _response("partial answer", finish="MAX_TOKENS"))
    assert ai._call("s", "p") == ("partial answer", "MAX_TOKENS")


def test_gemini_errors_become_readable_messages(monkeypatch):
    import pytest
    from google.genai import errors

    quota = errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    _fake_client(monkeypatch, quota)
    with pytest.raises(ai.AIUnavailable, match="quota"):
        ai._call("s", "p")

    _fake_client(monkeypatch, _response("", block_reason="SAFETY"))
    with pytest.raises(ai.AIUnavailable, match="declined"):
        ai._call("s", "p")

    _fake_client(monkeypatch, _response("", finish="SAFETY"))
    with pytest.raises(ai.AIUnavailable, match="declined"):
        ai._call("s", "p")
