# API for the frontend

Start it:

```bash
uvicorn server:app --reload --port 8000
```

Then open http://localhost:8000/docs. Every endpoint is listed there and you can try them
in the browser. No key? Run `PANACHE_FAKE_LLM=1 uvicorn server:app --port 8000` and you get
the scripted fake model (same response shape, real search).

`user_id` is any string you pick per user (we don't have login). Same id = same closet.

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
my closet" or "this is my moodboard".

Use still JPEG, PNG, or WebP images up to 40 megapixels. Convert HEIC photos to JPEG before
uploading. Both chat endpoints return HTTP 400 with per-image errors if all supplied images
are rejected. If some images are valid, the request continues with those images and the
response (or final stream result) includes `upload_errors` entries with `position` (1-based),
`image_id`, and `reason`. The chat reply also explains which images were skipped.
When a readable closet photo cannot be classified, the result includes `closet_photo_errors`
with the image ID and reason. The reply gives retake or re-upload instructions.

`budget_max` and `size` are saved to the user's preferences. Leave a field out to keep
what's saved; send it as `null` or `""` to clear it. So a form that always sends both
fields clears a value when the user empties its box. A value of only spaces counts as empty.
A `budget_max` of 0 or less, or infinity or NaN, is rejected with a 422.

Response:

```json
{"reply": "text for the chat bubble",
 "outfits": [{"title": "Outfit 1", "why": "...",
              "closet_items": [{"item_id": "c1a2b3c4", "category": "bottom", "type": "jeans",
                                "color": "blue", "style_tags": ["y2k"], "description": "..."}],
              "listings": [{"id": "...", "title": "...", "price": 24.49, "currency": "USD",
                            "image_url": "https://...", "url": "https://store.com/...",
                            "seller": "Ragstock", "condition": ["secondhand"],
                            "available": true, "source": "shopify"}],
              "total_price": 24.49, "budget_max": 50}],
 "listings": [...],
 "search_source": "shopify | fallback_dataset | null",
 "trace": [{"tool": "retrieve_memory", "args": {...}, "ok": true}],
 "hit_tool_limit": false,
 "closet": [{"item_id": "...", "...": "...", "photo_url": "/closet/mansi-test/c1a2b3c4/photo"}]}
```

`budget_max` is the budget for one whole outfit, not per item. Send it on every message of a
conversation, or leave it out and the agent uses what the user said in the chat or asks.
The last form value is saved (see `GET /users/{user_id}` → `preferences`) so you can pre-fill
the form, but it isn't applied unless you send it. `total_price` is what the
listings in that outfit add up to (closet pieces are free) and stays within `budget_max`.

`outfits` can be empty (for example when the agent asks a follow-up question). Then just
show `reply`. Prices and links in the cards come straight from the search results, not from
the model.

Live listings require an HTTP(S) merchant link. When a recognized size is requested, listings
with a known mismatch are skipped. Listing cards may include `size` from the catalog variant
and `size_status` of `match` or `unverified`. Check the merchant's sizing if unverified.
Users can give several acceptable sizes in chat, such as “size XS and S” or “sizes 2, 4, or 6,”
or send a list as text in the size form, such as `"XS, S"`. Sizing systems are compared without
conversion. Brand-specific labels and ambiguous ranges can remain unverified.

## POST /chat/stream

Same body. Returns server-sent events, one `data: {json}` per line, for the progress panel:

```
data: {"type": "tool_start", "tool": "search_products", "label": "Searching for secondhand pieces"}
data: {"type": "tool_end", "tool": "search_products", "ok": true}
data: {"type": "result", "reply": "...", "outfits": [...], ...}
```

The last event is `result` (same fields as /chat) or `{"type": "error", "message": "..."}`.
Use `fetch` and read the body stream. `EventSource` won't work because this is a POST.

## Closet

| | |
|---|---|
| `GET /closet/{user_id}` | `{"items": [...]}` |
| `PATCH /closet/{user_id}/{item_id}` | fix tags. body: any of `category`, `type`, `color`, `style_tags`, `description` |
| `DELETE /closet/{user_id}/{item_id}` | remove one item |
| `GET /closet/{user_id}/{item_id}/photo` | the photo |

`category` is one of `top, bottom, dress, outerwear, shoes, bag, accessory`. The closet holds
10 items max.

## Feedback

`POST /feedback` for the thumbs up / down buttons:

```json
{"user_id": "mansi-test", "rating": "up", "outfit_title": "Outfit 1",
 "listing_ids": ["..."], "titles": ["Vintage denim jacket"], "note": "optional"}
```

`rating` is `"up"` or `"down"`. A thumbs-down listing ranks lower next time. A request with
no `listing_ids`, `titles` or `note` is rejected with a 400. The same rating on the same
listings and titles within 2 minutes, with no new note, repeats the latest entry (a double
click) and is saved once; a note the latest entry lacked is added to it.

## User data

- `GET /users/{user_id}`: everything saved about them (style profile, preferences, feedback, closet)
- `DELETE /users/{user_id}`: deletes all of it
