# Tool contracts

Every tool is a Python function with the same signature:

```python
def tool_name(args: dict, ctx: dict) -> dict
```

- `args` is what the model passes in (defined in `agent/tools/schemas.py`).
- `ctx` is filled in by the agent loop, not the model:
  - `ctx["user_id"]`: who is asking
  - `ctx["uploads"]`: `{image_id: base64 string}` for photos sent with this message
  - `ctx["state"]`: scratch space for this one request (see below)
- Return a plain dict that can be turned into JSON. If something goes wrong, raise an
  exception or return `{"error": "..."}`. The loop catches both and tells the model.

To plug in a real tool, replace the stub in `agent/tools/__init__.py`.

## Shared shapes

**Closet item**
```json
{"item_id": "c1", "type": "jeans", "color": "light blue",
 "style_tags": ["y2k", "casual"], "description": "light wash low-rise flare jeans",
 "image_id": "optional"}
```

**Style profile**
```json
{"tags": ["y2k"], "colors": ["denim blue", "pink"], "summary": "one or two sentences"}
```

**Listing** (comes only from `search_products`)
```json
{"id": "...", "title": "...", "price": 24.49, "currency": "USD",
 "image_url": "https://...", "url": "https://store.com/...", "seller": "Ragstock",
 "condition": ["secondhand"], "available": true, "source": "shopify"}
```

## The tools

| Tool | args | returns | also writes to `ctx["state"]` | owner |
|---|---|---|---|---|
| `analyze_style` | `keywords?: [str]`, `image_id?: str` | `{"style_profile": {...}}` | `style_profile` | Hailey |
| `analyze_closet` | `image_ids: [str]` | `{"items": [closet item]}` | `analyzed_items` (dict by `item_id`) | Hailey |
| `save_closet` | `item_ids?: [str]` (empty = all analyzed) | `{"saved": n, "item_ids": [...]}` | | Hailey |
| `retrieve_memory` | `query: str` | `{"style_profile", "preferences", "feedback", "closet_items"}` | `style_profile`, `closet_items` (dict by `item_id`) | Hailey |
| `search_products` | `query: str`, `budget_max?: number`, `image_id?: str`, `limit?: int` | `{"source", "count", "listings": [short listing], "note?"}` | `listings` (dict by `id`), `budget_max`, `search_source` | Farah |
| `rank_products` | `listing_ids?: [str]` (empty = all found) | `{"ranked": [{"id", "score", "reason"}]}` | `ranked` | Esha |
| `recommend_outfits` | `listing_ids?: [str]`, `occasion?: str` | `{"outfits": [{"title", "closet_item_ids", "listing_ids", "why"}]}` | `outfits` | Esha |

Why tools pass ids and not whole listings: the full listing (price, link, image) stays in
`ctx["state"]["listings"]`, and the final outfit cards are built from that. The model never
retypes a price or a link, so it can't get one wrong or make one up.

## What the frontend gets back

`run_agent(...)` returns:

```json
{"reply": "text for the chat bubble",
 "outfits": [{"title": "...", "why": "...", "closet_items": [...], "listings": [...]}],
 "listings": [...],
 "search_source": "shopify | fallback_dataset",
 "trace": [{"tool": "retrieve_memory", "args": {...}, "ok": true}],
 "hit_tool_limit": false}
```

Progress events sent to `on_progress` while it runs:

```json
{"type": "tool_start", "tool": "search_products", "label": "Searching for secondhand pieces"}
{"type": "tool_end", "tool": "search_products", "ok": true}
{"type": "done"}
```

## Open questions

- Feedback (thumbs up/down) isn't a tool yet. Do we add `save_feedback`, or does the frontend
  write it straight to the store?
- `data/fallback_sample.json` is placeholder data. We still need to pick the real backup dataset.
- How do uploaded photos get from the frontend to `ctx["uploads"]`? Right now it expects base64.
