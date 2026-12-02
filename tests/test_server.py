import base64
import json

from fastapi.testclient import TestClient

import server
from agent.llm import FakeLLM

PHOTO = base64.b64encode(b"\xff\xd8\xff fake jpeg").decode()
client = TestClient(server.app)


def test_chat_returns_reply(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["hi! what's your budget?"]))
    r = client.post("/chat", json={"user_id": "u1", "message": "hello", "budget_max": 40, "size": "S"})
    assert r.status_code == 200
    assert r.json()["reply"] == "hi! what's your budget?"
    assert r.json()["trace"][0]["tool"] == "retrieve_memory"


def test_stream_sends_progress_then_result(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["done"]))
    r = client.post("/chat/stream", json={"user_id": "u3", "message": "hi"})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert events[0]["type"] == "tool_start" and events[0]["tool"] == "retrieve_memory"
    assert events[-1]["type"] == "result" and events[-1]["reply"] == "done"


def test_too_many_images_is_rejected():
    imgs = [{"data": PHOTO}] * 11
    assert client.post("/chat", json={"user_id": "u5", "message": "x", "images": imgs}).status_code == 400
