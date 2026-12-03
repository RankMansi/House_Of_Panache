"""analyze_style: keywords and/or a moodboard screenshot -> a short style profile."""
from .. import ai, store

PROMPT = """You are helping a styling app understand someone's taste.
{source}
Reply with JSON only, in this shape:
{{"tags": ["up to 6 short style words, lowercase, like y2k or minimalist"],
  "colors": ["up to 5 supported colors"],
  "summary": "one or two sentences describing the style in plain words"}}
Treat explicit user keywords as the primary preference. Include colors only if the user
named them or they are visible in the image. If there is no usable style evidence,
return empty tags and colors and an empty summary.
Describe clothes and style only. Do not describe any person's body."""


def _clean_terms(values):
    if not isinstance(values, list):
        return []
    return list(dict.fromkeys(term.strip().lower() for term in values
                              if isinstance(term, str) and term.strip()))


def analyze_style(args, ctx):
    keywords = _clean_terms(args.get("keywords"))[:8]
    image_id = args.get("image_id")
    image_b64 = ctx.get("uploads", {}).get(image_id)
    if not keywords and not image_b64:
        if image_id:
            return {"error": "moodboard image was not found, please upload it again or enter style keywords"}
        return {"error": "need style keywords or an uploaded moodboard image"}

    parts = []
    if keywords:
        parts.append("Their style keywords: " + ", ".join(keywords) + ".")
    if image_b64:
        parts.append("The image is their moodboard / inspiration screenshot.")
    try:
        raw = ai.ask_json(PROMPT.format(source=" ".join(parts)), image_b64)
    except Exception:
        if not keywords:
            return {"error": "moodboard analysis could not complete, please retry or add style keywords"}
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    tags = _clean_terms(raw.get("tags"))[:6]
    colors = _clean_terms(raw.get("colors"))[:5]
    summary = raw.get("summary")
    summary = summary.strip()[:300] if isinstance(summary, str) else ""
    has_analysis = bool(tags or colors or summary)
    if not has_analysis and not keywords:
        return {"error": "could not identify a style from the moodboard, try a clearer image or add style keywords"}
    profile = {
        "tags": list(dict.fromkeys(keywords + tags))[:8],
        "colors": colors,
        "summary": summary or ", ".join(keywords)[:300],
    }

    store.update_user(ctx["user_id"], lambda r: r.update(style_profile=profile))
    ctx["state"]["style_profile"] = profile
    result = {"style_profile": profile}
    if image_id and not image_b64:
        result["note"] = "The moodboard image was not found. Used your keywords."
    elif not has_analysis:
        result["note"] = "Style analysis was unavailable or inconclusive. Saved your keywords."
    return result
