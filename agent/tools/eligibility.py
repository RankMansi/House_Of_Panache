"""Conservative size and merchant-link checks for catalog records."""
import re
from urllib.parse import urlsplit

from .categories import guess_category, listing_category, words

APPAREL = {"top", "bottom", "dress", "outerwear"}
ALPHA = {
    "xxs": "xxs", "xs": "xs", "s": "s", "m": "m", "l": "l", "xl": "xl", "xxl": "xxl",
    "extra small": "xs", "small": "s", "medium": "m", "large": "l", "extra large": "xl",
    "extra extra small": "xxs", "extra extra large": "xxl",
    "one size": "one size", "one size fits all": "one size", "os": "one size", "osfa": "one size",
}
VALUE = "|".join(sorted(ALPHA, key=len, reverse=True)) + r"|x{2,}l|[0-9]+xl?|[0-9]+(?:\.[0-9]+)?"
SIZE_PREFIX = r"(?:sizes?|sz)\s*[: ]\s*"
SYSTEM = r"(?:us|uk|eu)"
SIZE_VALUE = re.compile(rf"(?:{SIZE_PREFIX})?(?:(?P<system>{SYSTEM})\s+)?(?P<value>{VALUE})", re.I)
SIZE_TOKEN = rf"(?:{SIZE_PREFIX})?(?:{SYSTEM}\s+)?(?:{VALUE})\b(?!\s*[-–—]|\.\d)"
SEPARATOR = r"(?:\s*,\s*(?:(?:and|or)\s+)?|\s*(?:/|&)\s*|\s+(?:and|or)\s+)"
TAGGED_SIZE = re.compile(rf"\b{SIZE_PREFIX}({SIZE_TOKEN}(?:{SEPARATOR}{SIZE_TOKEN})*)", re.I)
CLEAR_SIZE = re.compile(r"\b(?:no size preference|any size)\b", re.I)
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", re.I)


def _size(value):
    if not isinstance(value, str):
        return None
    match = SIZE_VALUE.fullmatch(" ".join(value.lower().split()))
    if not match:
        return None
    label = match["value"]
    if label in ALPHA:
        return None, ALPHA[label]
    if label.endswith("xl") or re.fullmatch(r"x{2,}l", label):
        count = (label[:-2].lstrip("0") or "0") if label[0].isdigit() else str(len(label) - 1)
        return None, {"1": "xl", "2": "xxl"}.get(count, f"{count}xl")
    if label.endswith("x"):
        return None, label
    number = label.rstrip("0").rstrip(".") if "." in label else label
    return match["system"], number


def _size_list(text):
    if not isinstance(text, str):
        return set()
    labels = set()
    system = None
    for part in re.split(SEPARATOR, text.strip(), flags=re.I):
        label = _size(part)
        if label is None:
            return set()
        if _numeric(label):
            system = label[0] or system
            label = system, label[1]
        labels.add(label)
    return labels


def _tagged_sizes(text):
    return {label for match in TAGGED_SIZE.finditer(text) for label in _size_list(match[1])}


def _adjacent_category(text):
    """Use the garment near the size phrase before considering the whole request."""
    match = TAGGED_SIZE.search(text)
    if match:
        before = words(text[:match.start()])[-3:][::-1]
        after = words(text[match.end():])[:3]
        for near in (after, before):
            for word in near:
                if word in {"and", "or", "with", "but"}:
                    break
                category = guess_category(word)
                if category:
                    return category
    return guess_category(text)


def _numeric(size):
    return size[1].replace(".", "").isdigit()


def requested_sizes(ctx, query):
    """Return acceptable sizes and, when known, the category they apply to."""
    request = ctx.get("shopping_request", "")
    if CLEAR_SIZE.search(request):
        return set(), None
    messages = [*ctx.get("shopping_history", ()), request]
    category = next((category for text in reversed(messages) if (category := _adjacent_category(text))), None)
    explicit = _tagged_sizes(request)
    if explicit:
        return explicit, category or guess_category(query)
    form = ctx.get("preferences") or {}
    if "size" in form:
        sizes = _size_list(form["size"])
        scope = (category or guess_category(query)) if any(_numeric(size) for size in sizes) else None
        return sizes, scope
    for text in reversed(messages[:-1]):
        if CLEAR_SIZE.search(text):
            break
        explicit = _tagged_sizes(text)
        if explicit:
            return explicit, _adjacent_category(text) or category or guess_category(query)
    return set(), None


def size_status(listing, targets, target_category):
    category = listing_category(listing)
    if not targets or (target_category and category and category != target_category):
        return None
    if not target_category and category not in APPAREL:
        return None
    if category == "shoes":
        targets = {target for target in targets if _numeric(target)}
    if not targets:
        return None

    if listing.get("size"):
        listed = _size(listing["size"])
    else:
        labels = _tagged_sizes(listing["title"])
        listed = labels.pop() if len(labels) == 1 else None
    if listed in targets:
        return "match"
    if not listed or any(listed[0] != target[0] or _numeric(listed) != _numeric(target) for target in targets):
        return "unverified"
    return "mismatch"


def valid_merchant_url(value):
    if not isinstance(value, str) or any(char.isspace() or ord(char) < 32 or char == "\\" for char in value):
        return False
    try:
        url = urlsplit(value)
        host = (url.hostname or "").rstrip(".").encode("idna").decode("ascii")
        return (url.scheme in {"http", "https"} and bool(HOST.fullmatch(host))
                and url.username is None and (url.port is None or url.port > 0))
    except (ValueError, UnicodeError):
        return False
