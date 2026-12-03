import base64
import json

import pytest
from fastapi.testclient import TestClient

import server
from agent import ai, store
from agent.llm import FakeLLM
from agent.loop import new_state
from agent.tools.memory import retrieve_memory

PHOTO = base64.b64encode(b"\xff\xd8\xff fake jpeg").decode()
client = TestClient(server.app)


def test_chat_returns_reply_and_saves_form_preferences(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["hi! what's your budget?"]))
    r = client.post("/chat", json={"user_id": "u1", "message": "hello", "budget_max": 40, "size": "S"})
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "hi! what's your budget?" and body["closet"] == []
    assert store.load_user("u1")["preferences"] == {"budget_max": 40, "size": "S"}


def test_form_fields_left_out_are_kept_and_sent_empty_are_cleared(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["ok"]))
    chat = lambda **form: client.post("/chat", json={"user_id": "u1", "message": "hi", **form})

    chat(budget_max=40, size="S")
    chat()  # a client that doesn't send the form at all
    assert store.load_user("u1")["preferences"] == {"budget_max": 40, "size": "S"}

    chat(budget_max=None, size="M")  # the budget box emptied, size changed
    assert store.load_user("u1")["preferences"] == {"size": "M"}

    chat(budget_max=None, size="")  # both boxes emptied
    assert store.load_user("u1")["preferences"] == {}
    assert client.get("/users/u1").json()["preferences"] == {}


def test_stream_clears_form_fields_too(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["ok"]))
    client.post("/chat", json={"user_id": "u1", "message": "hi", "budget_max": 40, "size": "S"})
    with client.stream("POST", "/chat/stream", json={"user_id": "u1", "message": "hi", "size": ""}) as r:
        list(r.iter_lines())
    assert store.load_user("u1")["preferences"] == {"budget_max": 40}


def test_upload_closet_photo_through_chat_then_edit_and_delete(monkeypatch):
    monkeypatch.setattr(ai, "ask_json", lambda prompt, image=None: {
        "is_clothing": True, "category": "top", "type": "tee", "color": "white",
        "style_tags": ["casual"], "description": "white tee"})
    monkeypatch.setattr(ai, "embed", lambda texts: [[1.0] for _ in texts])
    script = [[("analyze_closet", {"image_ids": ["p1"]})], [("save_closet", {})], "saved it"]
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(script))

    r = client.post("/chat", json={"user_id": "u2", "message": "add this to my closet",
                                   "images": [{"id": "p1", "data": "data:image/jpeg;base64," + PHOTO}]})
    item = r.json()["closet"][0]
    assert item["description"] == "white tee" and item["photo_url"]
    assert client.get(item["photo_url"]).headers["content-type"] == "image/jpeg"

    r = client.patch(f"/closet/u2/{item['item_id']}", json={"color": "cream"})
    assert r.json()["color"] == "cream"
    assert client.patch("/closet/u2/nope", json={"color": "red"}).status_code == 404
    assert client.patch(f"/closet/u2/{item['item_id']}", json={"category": "spaceship"}).status_code == 400

    assert client.delete(f"/closet/u2/{item['item_id']}").json() == {"deleted": True}
    assert client.get("/closet/u2").json() == {"items": []}


def test_stream_sends_progress_then_result(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["done"]))
    r = client.post("/chat/stream", json={"user_id": "u3", "message": "hi"})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert events[0]["type"] == "tool_start" and events[0]["tool"] == "retrieve_memory"
    assert events[-1]["type"] == "result" and events[-1]["reply"] == "done"


@pytest.mark.parametrize("embedding_available_during_edit", [True, False])
def test_closet_correction_drives_later_semantic_retrieval(monkeypatch, embedding_available_during_edit):
    closet = [
        {"item_id": f"c{n}", "type": "tee", "description": "cotton tee", "embedding": [1.0, 0.0]}
        for n in range(7)
    ]
    closet.append({"item_id": "jacket", "type": "jacket", "color": "brown",
                   "description": "brown jacket", "embedding": [1.0, 0.0]})
    store.update_user("u1", lambda record: record["closet"].extend(closet))

    query = "something monochrome for layering"

    def embed(texts):
        vectors = []
        for text in texts:
            if text != query:
                assert "black" in text
                assert "brown" not in text
            vectors.append([0.0, 1.0])
        return vectors

    if embedding_available_during_edit:
        monkeypatch.setattr(ai, "embed", embed)
    response = client.patch("/closet/u1/jacket", json={"color": "black"})
    assert response.status_code == 200
    assert response.json()["color"] == "black"
    saved = store.load_user("u1")["closet"][-1]
    expected_embedding = [0.0, 1.0] if embedding_available_during_edit else None
    assert saved["embedding"] == expected_embedding

    monkeypatch.setattr(ai, "embed", embed)
    memory = retrieve_memory({"query": query}, {"user_id": "u1", "state": new_state()})
    assert memory["closet_items"][0]["item_id"] == "jacket"
    assert memory["closet_items"][0]["color"] == "black"


def test_feedback_and_delete_everything():
    r = client.post("/feedback", json={"user_id": "u4", "rating": "up", "listing_ids": ["x"],
                                       "titles": ["pink tee"], "outfit_title": "Outfit 1"})
    assert r.json()["saved"] is True
    assert client.post("/feedback", json={"user_id": "u4", "rating": "meh"}).status_code == 400
    assert client.get("/users/u4").json()["feedback"][0]["titles"] == ["pink tee"]
    assert client.delete("/users/u4").json() == {"deleted": True}
    assert client.get("/users/u4").json()["feedback"] == []


def test_too_many_images_is_rejected():
    imgs = [{"data": PHOTO}] * 11
    assert client.post("/chat", json={"user_id": "u5", "message": "x", "images": imgs}).status_code == 400


@pytest.mark.parametrize("empty", ["", "  "])
def test_an_emptied_budget_box_sent_as_a_string_clears_it(monkeypatch, empty):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["ok"]))
    client.post("/chat", json={"user_id": "u1", "message": "hi", "budget_max": 40, "size": "S"})
    r = client.post("/chat", json={"user_id": "u1", "message": "hi", "budget_max": empty})
    assert r.status_code == 200
    assert store.load_user("u1")["preferences"] == {"size": "S"}


def test_a_size_of_only_spaces_clears_the_saved_size(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["ok"]))
    client.post("/chat", json={"user_id": "u1", "message": "hi", "budget_max": 40, "size": "S"})
    assert client.post("/chat", json={"user_id": "u1", "message": "hi", "size": "  "}).status_code == 200
    assert store.load_user("u1")["preferences"] == {"budget_max": 40}
    client.post("/chat", json={"user_id": "u1", "message": "hi", "size": " M "})
    assert store.load_user("u1")["preferences"] == {"budget_max": 40, "size": "M"}


@pytest.mark.parametrize("budget", [0, -10, "inf", "nan"])
def test_a_budget_of_zero_or_less_is_rejected(monkeypatch, budget):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["ok"]))
    r = client.post("/chat", json={"user_id": "u1", "message": "hi", "budget_max": budget})
    assert r.status_code == 422


def test_the_model_sees_this_messages_form_budget_but_not_an_old_one():
    store.update_user("u1", lambda r: r["preferences"].update(budget_max=30, size="S"))
    c = {"user_id": "u1", "state": new_state(), "preferences": {}}
    assert retrieve_memory({"query": "x"}, c)["preferences"] == {"size": "S"}
    c = {"user_id": "u1", "state": new_state(), "preferences": {"budget_max": 80}}
    assert retrieve_memory({"query": "x"}, c)["preferences"] == {"size": "S", "budget_max": 80}


def test_feedback_that_names_nothing_is_rejected():
    r = client.post("/feedback", json={"user_id": "u1", "rating": "down"})
    assert r.status_code == 400 and store.load_user("u1")["feedback"] == []
