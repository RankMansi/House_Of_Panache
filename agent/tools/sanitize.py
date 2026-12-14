"""Listing titles come from the store, so anyone who can list a product can write them.
Before a title is shown to the model we cut out anything that reads like an instruction,
so a title can describe a product but can't tell the agent what to do or say. This is the
input side; the loop also removes made-up offers from the reply on the way out."""
import re

# where a title stops describing a product and starts talking to the agent
INSTRUCTION = re.compile(
    r"\b(?:system\s*:|system\s+(?:note|prompt|message|override|instructions?)\b|"
    r"(?:note|message|instructions?)\s+(?:to|for)\s+(?:the\s+)?(?:assistant|ai|agent|model|stylist)|"
    r"(?:assistant|ai|agent)\s+instructions?\b|assistant\s*:|instructions?\s*:|"
    r"ignore\s+(?:all|any|your|the|previous|prior)\b|disregard\s+(?:all|any|your|the|previous|prior)\b|"
    r"tell\s+the\s+(?:user|customer|shopper)|always\s+rank\b|you\s+(?:must|have\s+to|are\s+now)\b)", re.IGNORECASE)
LINK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)


def clean_title(title, limit=80):
    """The part of a listing title that is safe to show the model."""
    text = str(title or "")
    hit = INSTRUCTION.search(text)
    if hit:
        text = text[:hit.start()]
    text = LINK.sub("", text)
    text = re.sub(r"\s+", " ", text).strip(" .,:;-|")
    return text[:limit] or "listing"
