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


# a size written without "size" in front: "Lioness XL Light Wash", "Jacket Womens Medium",
# "Floral Mini Skirt (S)". XS/XL/2X are sizes anywhere; S, M, L, small, medium and large only
# right after women's/men's, in brackets, or as the last word, since "large collar" isn't a size
_UNTAGGED = re.compile(
    r"(?:(?P<lead>\b(?:women'?s|womens|woman|men'?s|mens|man|ladies|juniors?|petites?)\s+)|(?P<open>[(\[]\s*))?"
    r"(?<![\w'.&-])(?P<val>xxs|xs|xxxl|xxl|[1-9]\s?xl|[1-9]x|xl|x[\s-]?large|xx[\s-]?large|extra[\s-]large|"
    r"extra[\s-]small|small|medium|large|s|m|l)(?![\w'&.-])(?P<close>\s*[)\]])?",
    re.IGNORECASE)
_STRONG = re.compile(r"^(?:xxs|xs|xxxl|xxl|[1-9]\s?xl|[1-9]x|xl|x[\s-]?large|xx[\s-]?large|extra[\s-]large|"
                     r"extra[\s-]small)$", re.IGNORECASE)
# "Vans Old Skool Womens 7", "Jacket Women 10": a number right after women's/men's
_GENDER_NUMBER = re.compile(r"\b(?:women'?s|womens|woman|men'?s|mens|ladies)\s+(\d{1,2}(?:\.5)?)(?![\d.]|\s*(?:pcs|pack|\"|in\b))",
                            re.IGNORECASE)
_FIT = {"tall", "petite", "petites", "regular", "plus", "long", "short", "slim", "relaxed"}
_SYSTEM_NUMBER = re.compile(r"\b(us|uk|eu)\s?(\d{1,2}(?:\.5)?)(?![\d.])", re.IGNORECASE)
_KIDS = re.compile(r"\b(?:girls?|boys?|kids?|youth|toddler|baby|infant|children'?s|junior'?s)\b", re.IGNORECASE)


def _untagged_sizes(title):
    labels = set()
    for m in _UNTAGGED.finditer(title):
        val = " ".join(m["val"].lower().replace("-", " ").split())
        at_end = not re.search(r"[a-z0-9]", title[m.end():], re.IGNORECASE)
        before = words(title[:m.start()])[-1:] or [""]
        after = words(title[m.end():])[:1] or [""]
        # "EU 40 Medium Navy", "M Medium Tall": next to another size, or to a fit ("tall")
        beside_size = (before[0] in _FIT or after[0] in _FIT or re.fullmatch(r"\d{1,2}|xs|s|m|l|xl|small|medium|large",
                                                                           before[0] + "") is not None
                       or after[0] in {"small", "medium", "large"})
        if not (_STRONG.match(m["val"]) or m["lead"] or (m["open"] and m["close"]) or at_end or beside_size):
            continue
        val = {"x large": "xl", "xlarge": "xl", "xx large": "xxl", "xxlarge": "xxl"}.get(val, val).replace(" ", "")
        label = _size(val)
        if label:
            labels.add(label)
    if not labels and not _KIDS.search(title):
        labels = {label for n in _GENDER_NUMBER.findall(title) if (label := _size(n))}
        # "Tee UK 10", "Dress US 6"
        labels |= {label for system, n in _SYSTEM_NUMBER.findall(title) if (label := _size(f"{system} {n}"))}
    return labels


# women's number sizes in letters, to compare "Size 10" with a form size of S. US sizes;
# UK sizes run 4 higher (a UK 10 is a US 6)
_US_WOMENS = {0: "xs", 2: "xs", 4: "s", 6: "s", 8: "m", 10: "m", 12: "l", 14: "l", 16: "xl", 18: "xl",
              20: "xxl", 22: "xxl"}
_WOMENS = re.compile(r"\b(?:women'?s|womens|woman|ladies|misses)\b", re.IGNORECASE)


def _as_letter(size):
    system, value = size
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n != int(n):
        return None
    # a UK 10 is a US 6, an EU 40 a US 8
    n = int(n) - {"uk": 4, "eu": 32}.get(system, 0)
    return _US_WOMENS.get(n)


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


def title_size(title):
    """The size a title names, for the card ("M", "EU 40"), or None if it names none or several."""
    labels = _tagged_sizes(title or "") or _untagged_sizes(title or "")
    if len(labels) != 1:
        return None
    system, value = next(iter(labels))
    return f"{system.upper()} {value}" if system else value.upper()


def size_status(listing, targets, target_category, womens=False):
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
        labels = _tagged_sizes(listing["title"]) or _untagged_sizes(listing["title"])
        listed = labels.pop() if len(labels) == 1 else None
    if listed in targets:
        return "match"
    # a women's number size against a letter size (or the other way): compare in letters.
    # not for shoes, whose numbers are a different scale
    womens = (womens or _WOMENS.search(listing.get("title") or "")) and not _KIDS.search(listing.get("title") or "")
    if listed and womens and category != "shoes" and _numeric(listed) != all(_numeric(t) for t in targets):
        mine = listed if not _numeric(listed) else (None, _as_letter(listed))
        wanted = {t if not _numeric(t) else (None, _as_letter(t)) for t in targets}
        if mine[1] and all(w[1] for w in wanted):
            return "match" if mine in wanted else "mismatch"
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
