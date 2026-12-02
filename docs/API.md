# API for the frontend

Start it:

```bash
uvicorn server:app --reload --port 8000
```

Then open http://localhost:8000/docs. Every endpoint is listed there and you can try them
in the browser. No key? Run `PANACHE_FAKE_LLM=1 uvicorn server:app --port 8000` and you get
the scripted fake model (same response shape, real search).

`user_id` is any string you pick per user (we don't have login).

## POST /chat

```json
{"user_id": "mansi-test",
 "message": "find me something y2k for brunch",
 "budget_max": 50,
 "size": "S",
 "history": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
 "images": [{"id": "photo1", "data": "<base64 or data:image/jpeg;base64,...>"}]}
```

Only `user_id` and `message` are required. Send closet photos or a moodboard screenshot in
`images` (max 10, about 6 MB each) and say what they are in the message, e.g. "add these to
my closet" or "this is my moodboard". (Photo analysis is still a stub, so the tags are fake for now.)

Response:

```json
{"reply": "text for the chat bubble",
 "outfits": [{"title": "Outfit 1", "why": "...",
              "closet_items": [{"item_id": "c1a2b3c4", "category": "bottom", "type": "jeans",
                                "color": "blue", "style_tags": ["y2k"], "description": "..."}],
              "listings": [{"id": "...", "title": "...", "price": 24.49, "currency": "USD",
                            "image_url": "https://...", "url": "https://store.com/...",
                            "seller": "Ragstock", "condition": ["secondhand"],
                            "available": true, "source": "shopify"}]}],
 "listings": [...],
 "search_source": "shopify | fallback_dataset | null",
 "trace": [{"tool": "retrieve_memory", "args": {...}, "ok": true}],
 "hit_tool_limit": false}
```

`outfits` can be empty (for example when the agent asks a follow-up question). Then just
show `reply`. Prices and links in the cards come straight from the search results, not from
the model.

## POST /chat/stream

Same body. Returns server-sent events, one `data: {json}` per line, for the progress panel:

```
data: {"type": "tool_start", "tool": "search_products", "label": "Searching for secondhand pieces"}
data: {"type": "tool_end", "tool": "search_products", "ok": true}
data: {"type": "result", "reply": "...", "outfits": [...], ...}
```

The last event is `result` (same fields as /chat) or `{"type": "error", "message": "..."}`.
Use `fetch` and read the body stream. `EventSource` won't work because this is a POST.

## Not there yet

Closet endpoints (list / edit tags / delete / photo), `POST /feedback`, and user-data
endpoints come once the storage part is in. Until then the closet you get back in the outfit
cards is the fake one from `agent/tools/stubs.py`.
