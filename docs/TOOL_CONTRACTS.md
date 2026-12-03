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

  - `ctx["preferences"]`: budget / size from the form, e.g. `{"budget_max": 50, "size": "S"}`.
    Only the fields the client sent; `retrieve_memory` saves them and a `None` or `""` value
    clears the saved one

The registry is `agent/tools/__init__.py`.

## Shared shapes

**Closet item**
```json
{"item_id": "c1", "type": "jeans", "color": "light blue",
 "category": "bottom", "style_tags": ["y2k", "casual"],
 "description": "light wash low-rise flare jeans", "image_id": "optional"}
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

| Tool | args | returns | also writes to `ctx["state"]` | file |
|---|---|---|---|---|
| `analyze_style` | `keywords?: [str]`, `image_id?: str` | `{"style_profile": {...}}` | `style_profile` | `style.py` |
| `analyze_closet` | `image_ids: [str]` | `{"items": [closet item]}` | `analyzed_items` (dict by `item_id`) | `closet.py` |
| `save_closet` | `item_ids?: [str]` (empty = all analyzed) | `{"saved": n, "item_ids": [...], "note?"}` | `closet_items` | `closet.py` |
| `retrieve_memory` | `query: str` | `{"style_profile", "preferences" (the budget only when this message's form sent one; a budget saved earlier is hidden), "feedback", "closet_items" (most relevant 6), "closet_size", "last_shown_outfits?"}` | `style_profile`, `closet_items` (dict by `item_id`, the whole closet), `feedback`, `last_shown`. Saves form values to preferences | `memory.py` |
| `search_products` | `query: str`, `budget_max?: number` (whole-outfit budget, also the per-item cap), `image_id?: str`, `limit?: int` | `{"source", "count", "listings": [short listing], "note?"}` (`note` also says how many listings the last answer showed were left out) | `listings` (dict by `id`), `budget_max`, `search_source`, `catalog_down` (true after a fallback, false again after a search that works) | `search.py` |
| `rank_products` | `listing_ids?: [str]` (empty = all found) | `{"ranked": [{"id", "score", "category", "reason"}]}` | `ranked` | `ranking.py` |
| `recommend_outfits` | `listing_ids?: [str]`, `occasion?: str`, `extras: ["outerwear" \| "bag" \| "accessory"]` (required, `[]` for none; closet first, then listings found, then its own quick search; never reported missing), `single_item?: bool` (one specific item was asked for, like "a white tee": each result is that listing plus closet pieces, nothing else bought or searched for). Required pieces the closet and listings don't cover, like shoes, get the same quick search before being reported missing | `{"outfits": [{"title", "closet_item_ids", "listing_ids", "listings": [{"id", "title", "price", "category"}], "total", "why"}], "prices", "budget?", "note?"}` (`note` when placeholder data is in an outfit) | `outfits` | `ranking.py` |
| `save_feedback` | `rating: "up" or "down"`, `listing_ids?`, `outfit_title?` (e.g. "Outfit 2"), `note?` | `{"saved": bool, "items": [titles], "note?"}`. Nothing is saved when it names no items and has no note. A repeat of the latest entry (same rating, same listings and titles, within 2 minutes, and no new note) isn't saved twice; a note the latest entry lacked goes on it. Anything else, like a note-only reaction after one about items, is saved as its own entry | | `memory.py` |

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

## How the pieces work

- **Loop limits** (`agent/loop.py`): 10 tool calls per request, then the model must answer. A call blocked by a
  per-tool limit still counts toward the 10.
  `search_products` runs at most twice per request (searches that return an error don't count,
  and `recommend_outfits`' own searches for missing pieces are separate). Within one model step,
  an identical repeated call runs once, and `rank_products` / `recommend_outfits` run at most
  once; the copies get the first result without counting toward any limit.
- **Store** (`agent/store.py`): one folder per user in `data/users/` with a `record.json`
  (style profile, preferences, feedback, closet, last_shown) and the closet photos. Not committed
  to git. `last_shown` holds the outfits and their listings from the latest answer that had
  outfits, because each message is a new request: feedback in the next message ("I don't like
  outfit 2") resolves against it, and the feedback entry keeps the listing titles and closet ids.
- **Vision and embeddings** (`agent/ai.py`): `analyze_style` and `analyze_closet` ask the vision
  model for JSON. `save_closet` stores an embedding per item. `retrieve_memory` embeds the request
  and returns the 6 closest closet items (all of them if the closet has 6 or fewer).
- **Ranking**: `score = 0.5 * style match + 0.25 * price + 0.25 * closet gap`. Style match is
  based on the current user message and saved profile using word overlap and embedding similarity.
  When the current message differentiates candidates, it gets 75% of the style component if a
  saved profile exists. Word overlap works during embedding outages. Closet gap is 1 if the user
  owns nothing in that category. Feedback adds `0.3 * (similarity to the closest liked title -
  similarity to the closest disliked title)`, from the last 20 feedback entries, using the same
  embedding call as style match (word overlap if embeddings fail). So a new listing like one
  the user liked moves up even though secondhand items rarely reappear. The exact listing the
  user thumbs-downed before also loses 0.3 and never fills a piece, but only if it got more
  thumbs-down than thumbs-up: a listing in both a liked and a disliked outfit isn't disliked.
- **Outfits**: each top listing gets closet pieces for the slots it's missing (a top needs a
  bottom and shoes, and so on). Among owned pieces for a slot, matching the request or occasion
  increases the score alongside listing and profile matches. If the closet has nothing for a slot we try another listing,
  and if there's none the `why` text says what's still missing. Each outfit lists its listings
  with their real price and category, because the pieces `recommend_outfits` finds itself never
  appear in a search result the model saw. Results of the quick search for a missing piece are
  ordered by how many request, occasion and style words their title shares, then by price.
  Placeholder backup listings (`source: fallback_dataset`) can lead an outfit but never fill a
  piece. If the outfits use any (or, with no outfits, any listing found is one), the reply says
  the live catalog was unavailable: the loop adds that line unless the reply already says so
  ("placeholder", "sample data", "the catalog is down"; just "our catalog" doesn't count).
  `guess_category` gives no category to things for clothes rather than clothes: words that are
  never worn (stickers, insoles, organizer, svg, sewing), words right after a shoe or bag word
  ("shoe laces", "shoe tree", "bag charm", "boot brush"), "pattern" right after any item word
  ("dress pattern"), and bags for other things ("laptop bag", "dust bag", "garment bag"). "Lace
  dress", "leopard pattern blouse" and "boots with red laces" keep theirs. An item word right
  before another only describes it: "dress trousers" are a bottom, "dress shoes" are shoes,
  "shirt dress" is a dress. A lead listing with
  no category gets no required pieces around it. While a search in the request has fallen back
  to the backup data (until one works again), the searches for missing pieces are skipped, so
  a hanging catalog isn't waited on again for each piece.
- **Show me more**: when a follow-up asks for more or different items ("2 more", "show me
  more", "something else", "other options", "none of these"), `search_products` leaves out the
  listings the last answer showed, unless nothing else is left. Other follow-ups ("more formal",
  "spend more", "use my jeans instead", "something else to pair with it") can show them. The
  last answer counts only if it's from this conversation: `last_shown` stores the chat's first
  user message, and it has to match.
- **Budget**: the budget covers everything bought for one outfit. Closet pieces are free. The
  budget from the form is a hard cap in `search_products` (the model can search lower but not
  higher), so no single item costs more than it. `recommend_outfits` keeps each outfit's total
  within it: required pieces first, each leaving enough for the cheapest option of the ones
  after it, then extras with what's left. A required piece that can't fit is reported in `why`.
  Searches for missing pieces are capped at the budget minus the cheapest main piece.
  A `budget_max` from the model only counts if the user gave that number as money ("$30",
  "under 30", "30 dollars", or a plain number answering the budget question), not any number
  they typed ("30th birthday", "size 10"). With no budget
  known, `search_products` doesn't search and returns an error telling the model to ask,
  unless the user said budget doesn't matter or the assistant already asked earlier in the chat.
  The loop sets each conversation's budget from the form, else from the chat
  (`conversation_budget`: "$70", "under 70", "70 dollars", or a plain number answering the
  budget question; "no budget" clears it). Only an assistant question about the budget counts
  as asking (`asks_budget`), not an answer that mentions it, and phrases like "doesn't matter" or
  "whatever" only clear the budget when they answer that question. Numbers followed by a count
  or unit ("3 options", "5 hours") and sizes aren't read as amounts. A budget saved from an earlier conversation is
  never applied on its own, so a $30 budget set for a tee doesn't cap a later wedding outfit.
- **Color and style exclusions**: requests such as “no red or blue jackets” filter matching listing
  titles and known closet attributes. “Except my Y2K trousers” applies only to owned pieces.
  The filter recognizes “early 2000s” and “early 2000s style” as aliases for Y2K. It carries
  exclusions across user turns supplied in chat history and clears them when the user says an
  attribute is fine. Missing listing attributes are reported as unverified.

The HTTP API the frontend calls is in `docs/API.md`.

## Still open

- `data/fallback_sample.json` is placeholder data. We still need to pick the real backup dataset.
- Ranking and outfit rules are simple on purpose. Tune the weights once the evals are running.
