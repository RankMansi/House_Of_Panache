"""Resolve shopping exclusions from explicit requests and known garment attributes."""
import re

from .categories import guess_category, words

COLORS = set("beige black blue brown cream gray green grey ivory navy orange pink purple red tan teal white yellow".split())
STYLES = {
    "athleisure", "bohemian", "boho", "business casual", "casual", "classic",
    "coquette", "cottagecore", "dark academia", "formal", "goth", "grunge",
    "maximalist", "minimalist", "old money", "oversized", "preppy", "punk",
    "quiet luxury", "retro", "sporty", "streetwear", "tailored", "vintage", "y2k",
}
ALIASES = {"early 2000s style": "y2k", "early 2000s": "y2k",
           # shades, so "no red" also leaves out a burgundy coat
           **dict.fromkeys(("burgundy", "maroon", "crimson", "scarlet", "oxblood", "wine"), "red"),
           **dict.fromkeys(("rust", "copper", "tangerine", "terracotta", "burnt orange", "coral"), "orange")}
TERMS = COLORS | STYLES | ALIASES.keys()
ATTRIBUTE = rf"\b(?:{'|'.join(re.escape(term) for term in sorted(TERMS, key=lambda term: (-len(term), term)))})\b"
ATTRIBUTE_LIST = rf"{ATTRIBUTE}(?:\s*(?:,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+){ATTRIBUTE})*"
EXCLUSION = re.compile(
    rf"\b(?:no|not|nothing|without|except|avoid|anything but|(?:don't|do not) want)\s+"
    rf"(?:(my|an?|any)\s+)?({ATTRIBUTE_LIST})(?:\s+([a-z]+))?"
)
RELATIVE_EXCLUSION = re.compile(
    rf"\b([a-z]+)\s+that\s+(?:isn't|is not|aren't|are not)\s+({ATTRIBUTE_LIST})"
)
ALLOW = re.compile(rf"({ATTRIBUTE})(?:\s+([a-z]+))?\s+(?:is|are)\s+(?:fine|okay|ok|allowed)\b")
ATTRIBUTE_MATCH = re.compile(ATTRIBUTE)
ALIAS_MATCH = re.compile(
    r"\b(?:" + "|".join(re.escape(term) for term in sorted(ALIASES, key=len, reverse=True)) + r")\b"
)


def request_exclusions(ctx, *, owned=False):
    """Replay restrictions from user turns in the current conversation."""
    exclusions = set()
    for request in [*ctx.get("shopping_history", ()), ctx.get("shopping_request", "")]:
        text = request.lower().replace("-", " ").replace("’", "'")
        changes = [(match.start(), False, match.groups()) for match in EXCLUSION.finditer(text)]
        changes.extend((match.start(), False, (None, match[2], match[1]))
                       for match in RELATIVE_EXCLUSION.finditer(text) if guess_category(match[1]))
        changes.extend((match.start(), True, (None, *match.groups())) for match in ALLOW.finditer(text))
        for _, allowed, (ownership, attributes, garment) in sorted(changes):
            if ownership == "my" and not owned:
                continue
            garment = garment or ""
            category = guess_category(garment) or guess_category(garment.removesuffix("s"))
            # "no red please": the word after isn't a garment, so the colour is out everywhere
            for term in ATTRIBUTE_MATCH.findall(attributes):
                attribute = ALIASES.get(term, term)
                if allowed:
                    exclusions = {(name, scope) for name, scope in exclusions
                                  if name != attribute or (category is not None and scope != category)}
                else:
                    exclusions.add((attribute, category))
    return exclusions


def matches_exclusion(exclusions, text, category):
    tokens = " " + " ".join(words(text)) + " "
    tokens = ALIAS_MATCH.sub(lambda match: ALIASES[match[0]], tokens)
    return any(f" {attribute} " in tokens and (scope is None or scope == category)
               for attribute, scope in exclusions)
