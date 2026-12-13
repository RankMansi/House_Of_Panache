import base64
import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

import server
from agent import ai, store
from agent.llm import FakeLLM
from agent.loop import new_state
from agent.tools.memory import retrieve_memory

def _photo(image_format="JPEG", **options):
    with io.BytesIO() as output:
        PILImage.new("RGB", (4, 4), "red").save(output, format=image_format, **options)
        return base64.b64encode(output.getvalue()).decode()


PHOTO = _photo()
client = TestClient(server.app)


def test_chat_returns_reply_and_saves_form_preferences(monkeypatch):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["hi! what are you shopping for?"]))
    r = client.post("/chat", json={"user_id": "u1", "message": "hello", "budget_max": 40, "size": "S"})
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "hi! what are you shopping for?" and body["closet"] == []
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


@pytest.mark.parametrize("endpoint", ["/chat", "/chat/stream"])
def test_ten_images_are_allowed_and_eleven_are_rejected(monkeypatch, endpoint):
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(["ok"]))
    request = {"user_id": "u5", "message": "x", "images": [{"data": PHOTO}] * 10}
    assert client.post(endpoint, json=request).status_code == 200
    request["images"].append({"data": PHOTO})
    response = client.post(endpoint, json=request)
    assert response.status_code == 400
    assert "at most 10" in response.json()["detail"]


@pytest.mark.parametrize("endpoint", ["/chat", "/chat/stream"])
@pytest.mark.parametrize(("data", "reason"), [
    ("", "empty"),
    ("data:image/jpeg;base64", "Invalid image data URL"),
    ("data:image/jpeg,abc", "Invalid image data URL"),
    ("data:image/jpeg;base64,", "empty"),
    ("%%%not-base64", "Invalid base64"),
    (base64.b64encode(b"plain text").decode(), "could not be read"),
    (_photo("GIF"), "Use a JPEG, PNG, or WebP"),
    (base64.b64encode(base64.b64decode(PHOTO)[:-32]).decode(), "could not be read"),
    ("data:image/heic;base64," + PHOTO, "For HEIC, export it as JPEG"),
    ("data:image/png;base64," + PHOTO, "does not match"),
])
def test_invalid_uploads_are_reported_before_model_calls(monkeypatch, endpoint, data, reason):
    monkeypatch.setattr(server, "make_llm", lambda: pytest.fail("invalid upload reached the model"))
    response = client.post(endpoint, json={"user_id": "photo-user", "message": "save photo",
                                           "images": [{"id": "bad", "data": data}]})
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "re-upload" in detail["message"]
    error, = detail["upload_errors"]
    assert error["position"] == 1 and error["image_id"] == "bad"
    assert reason in error["reason"]


@pytest.mark.parametrize(("image_format", "mime_type"), [
    ("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp"),
])
def test_supported_formats_accept_raw_and_data_url_base64(image_format, mime_type):
    data = _photo(image_format)
    wrapped = data[:20] + "\n" + data[20:]
    assert server._validated_image(wrapped) == data
    assert server._validated_image(f"data:{mime_type};base64,{wrapped}") == data


def test_upload_limits_apply_before_image_processing(monkeypatch):
    monkeypatch.setattr(server, "MAX_IMAGE_B64", len(PHOTO))
    assert server._validated_image(PHOTO) == PHOTO
    with pytest.raises(ValueError, match="too large"):
        server._validated_image(PHOTO + "AAAA")

    monkeypatch.setattr(server, "MAX_IMAGE_PIXELS", 16)
    assert server._validated_image(PHOTO) == PHOTO
    monkeypatch.setattr(server, "MAX_IMAGE_PIXELS", 15)
    with pytest.raises(ValueError, match="too many pixels"):
        server._validated_image(PHOTO)


def test_animated_png_requires_a_still_frame():
    frame = PILImage.new("RGB", (4, 4), "blue")
    animated = _photo("PNG", save_all=True, append_images=[frame], duration=100)
    with pytest.raises(ValueError, match="still frame"):
        server._validated_image(animated)


@pytest.mark.parametrize("endpoint", ["/chat", "/chat/stream"])
def test_mixed_uploads_save_valid_photo_and_explain_each_rejection(monkeypatch, endpoint):
    analyzed = []

    def analyze(prompt, image):
        analyzed.append(image)
        return {"is_clothing": True, "category": "top", "type": "tee", "description": "plain tee"}

    monkeypatch.setattr(ai, "ask_json", analyze)
    script = [[("analyze_closet", {"image_ids": ["good", "broken"]})], [("save_closet", {})], "saved it"]
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(script))
    response = client.post(endpoint, json={"user_id": "photo-user", "message": "save photos", "images": [
        {"id": "broken", "data": "###"}, {"id": "good", "data": PHOTO},
        {"id": "good", "data": _photo("PNG")},
    ]})

    assert response.status_code == 200
    if endpoint.endswith("/stream"):
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        result = events[-1]
        assert result["type"] == "result"
    else:
        result = response.json()
    assert analyzed == [PHOTO]
    assert [item["description"] for item in result["closet"]] == ["plain tee"]
    assert [error["position"] for error in result["upload_errors"]] == [1, 3]
    assert "already in use" in result["upload_errors"][1]["reason"]
    assert "Photo 1 skipped" in result["reply"] and "Photo 3 skipped" in result["reply"]


@pytest.mark.parametrize("endpoint", ["/chat", "/chat/stream"])
@pytest.mark.parametrize(("vision_result", "instruction", "include_good_photo"), [
    ({"is_clothing": None}, "retake", True),
    ({"is_clothing": False}, "retake", False),
    (RuntimeError("vision unavailable"), "re-upload", False),
])
def test_readable_bad_closet_photo_gives_guidance_even_when_model_omits_it(
    monkeypatch, endpoint, vision_result, instruction, include_good_photo
):
    images = [{"id": "unclear", "data": PHOTO}]
    answers = [vision_result]
    if include_good_photo:
        images.append({"id": "good", "data": _photo("PNG")})
        answers.append({"is_clothing": True, "category": "top", "type": "tee"})
    answers = iter(answers)

    def analyze(prompt, image):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ai, "ask_json", analyze)
    script = [[("analyze_closet", {"image_ids": [image["id"] for image in images]})],
              [("save_closet", {})], "Done."]
    monkeypatch.setattr(server, "make_llm", lambda: FakeLLM(script))
    response = client.post(endpoint, json={"user_id": "photo-user", "message": "save photos", "images": images})

    assert response.status_code == 200
    if endpoint.endswith("/stream"):
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        result = events[-1]
        assert result["type"] == "result"
    else:
        result = response.json()
    error, = result["closet_photo_errors"]
    assert error["image_id"] == "unclear"
    assert instruction in error["reason"] and instruction in result["reply"]
    assert len(result["closet"]) == int(include_good_photo)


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
