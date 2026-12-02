"""The two model calls the tools need besides the main chat loop: looking at a
photo and getting an embedding. Kept in one place so tests can swap them out."""
import json
import math
import os

_client = None


class AIUnavailable(Exception):
    pass


def _get_client():
    global _client
    if _client is None:
        if not os.getenv("OPENAI_API_KEY"):
            raise AIUnavailable("OPENAI_API_KEY is not set")
        from openai import OpenAI

        _client = OpenAI()
    return _client


def image_type(image_b64):
    if image_b64.startswith("iVBOR"):
        return "image/png"
    if image_b64.startswith("UklGR"):
        return "image/webp"
    return "image/jpeg"


def ask_json(prompt, image_b64=None):
    """Ask the model a question (optionally about one image) and get a dict back."""
    content = [{"type": "text", "text": prompt}]
    if image_b64:
        url = f"data:{image_type(image_b64)};base64,{image_b64}"
        content.append({"type": "image_url", "image_url": {"url": url, "detail": "low"}})
    resp = _get_client().chat.completions.create(
        model=os.getenv("OPENAI_VISION_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4o-mini",
        messages=[{"role": "user", "content": content}],
        response_format={"type": "json_object"},
    )
    return json.loads(resp.choices[0].message.content or "{}")


def embed(texts):
    resp = _get_client().embeddings.create(
        model=os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small"), input=list(texts))
    return [d.embedding for d in resp.data]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
