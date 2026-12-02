"""analyze_style: keywords and/or a moodboard screenshot -> a short style profile."""
from .. import ai, store

PROMPT = """You are helping a styling app understand someone's taste.
{source}
Reply with JSON only, in this shape:
{{"tags": ["3 to 6 short style words, lowercase, like y2k or minimalist"],
  "colors": ["3 to 5 colors that show up most"],
  "summary": "one or two sentences describing the style in plain words"}}
Describe clothes and style only. Do not describe any person's body."""


def analyze_style(args, ctx):
    keywords = [k.strip().lower() for k in (args.get("keywords") or []) if k and k.strip()]
    image_b64 = ctx.get("uploads", {}).get(args.get("image_id"))
    if not keywords and not image_b64:
        return {"error": "need style keywords or an uploaded moodboard image"}

    parts = []
    if keywords:
        parts.append("Their style keywords: " + ", ".join(keywords) + ".")
    if image_b64:
        parts.append("The image is their moodboard / inspiration screenshot.")
    raw = ai.ask_json(PROMPT.format(source=" ".join(parts)), image_b64)

    tags = [str(t).lower() for t in raw.get("tags", [])][:6]
    for k in keywords:  # what the user typed always stays in
        if k not in tags:
            tags.insert(0, k)
    profile = {
        "tags": tags[:8],
        "colors": [str(c).lower() for c in raw.get("colors", [])][:5],
        "summary": str(raw.get("summary", ""))[:300],
    }

    store.update_user(ctx["user_id"], lambda r: r.update(style_profile=profile))
    ctx["state"]["style_profile"] = profile
    return {"style_profile": profile}
