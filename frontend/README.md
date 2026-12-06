# House of Panache: frontend design and build prompt

The frontend in this folder is built from this brief: Vite + React + TypeScript,
with a landing page at `/` and the Studio at `/studio`. See "Running it" at the
bottom. Two things differ from the prompt below. The Eras toggle switches
between colour and ink line art instead of pixel and ink. On tablets the
Studio uses the same bottom tab bar as on phones instead of slide-over drawers.

You can also paste everything from "The prompt" down into Cursor, Claude, Codex
or v0 to regenerate it. The app is a vintage-styled landing page plus a Studio,
and the Studio uses every endpoint in `server.py`.

The backend is already done. The frontend only talks to the HTTP API in
`docs/API.md`, so nothing in `agent/` needs to change.

---

## Where the look comes from

I went through the four galleries and kept the designs that fit a vintage,
secondhand-fashion feel and that also fit how the agent actually works.

| Source | Design | What we take from it |
|---|---|---|
| [uberdesigner.ai](https://uberdesigner.ai/t/fiorinda) | **Fiorinda** (a trattoria site styled as a 1962 Italian newspaper) | The main idea. The landing page is a newspaper front page: big Didone masthead, issue number and date, thin column rules, small red section labels, line-art illustration, and a curled corner that says "turn the page, step inside". Turning the page takes you into the Studio. |
| [uberdesigner.ai](https://uberdesigner.ai/t/ticket-seller) | **Ticket Seller** (a ticket prints out as a paper receipt) | Each outfit's total prints as a thermal receipt, with pieces, prices, a TOTAL line against your budget and a barcode. The prices come straight from the API. |
| [uberdesigner.ai](https://uberdesigner.ai/t/nora-vale) | **Nora Vale** (darkroom portfolio with a contact sheet and prints that develop) | Closet uploads "develop" like darkroom prints: they fade in from dark sepia to full colour while the vision model reads them. The closet is shown as a contact sheet of frames. |
| [uberdesigner.ai](https://uberdesigner.ai/t/047r) | **047r** (fashion magazine, photos open from the centre like pages) | Outfit cards are laid out like a magazine spread, with an italic serif headline and a mono kicker line. |
| [awwwards.com](https://www.awwwards.com/sites/https-timah-design-eras) | **Timah Kabba, "The Different Eras of Me"** | A row of figures on a dotted line, each labelled with an era. We use it as "The Eras of Style" (60s mod, 70s boho, 80s power, 90s grunge, Y2K). Clicking an era opens the Studio with a matching request filled in. |
| [awwwards.com](https://www.awwwards.com/sites/2027-design-report) | **2027 Design Report, "The Age of Authored Intelligence"** | Art Deco display type between hairline rules, plus warm spotlight vignetting. Used for section openers. |
| [awwwards.com](https://www.awwwards.com/sites/seeing-double) | **Seeing Double** | The palette: cream paper, near-black ink and a warm orange-mustard accent, with thick-outlined retro line art. The way its glass fills with beer gives us the budget meter, which fills as the outfit total rises. |
| [21st.dev](https://21st.dev/@kedhareswer/templates/ai-voice-agent-landing-page) | **Wayfern, AI voice agent landing** | Floating chat bubbles over a painted band, showing the agent mid-task. On our landing page a short fake conversation plays out over a sepia photo band. |

Notes on coverage:

- **Variant** (`variant.com/community`) redirects to a sign-in page, and its
  style picker also needs an account, so nothing from it could be reviewed.
- **21st.dev** shows 4 of its 492 templates without an account. I reviewed
  the 12 that the page renders. Most are modern SaaS layouts, and only Wayfern
  matched the brief.
- **Awwwards**: I reviewed all 31 sites on the current Web & Interactive page.
  **Uber Designer**: I searched its library of 1,575 templates for vintage,
  retro, editorial, fashion, paper, newspaper, magazine and boutique, then
  reviewed 24 candidates.

---

## The prompt

> Build the frontend for **House of Panache**, a closet-aware AI stylist. It
> looks at the clothes you own, learns your style, and puts together outfits
> from your closet plus secondhand pieces you can actually buy from real
> Shopify stores. The backend is a FastAPI server that already works. Build a
> **landing page** (`/`) and a **Studio** (`/studio`) where every backend
> feature is usable. Make it feel like a 1960s–70s fashion gazette and a
> vintage tailor's atelier, not a SaaS dashboard.

### 1. Stack

- Vite + React 18 + TypeScript, React Router (`/` and `/studio`).
- Tailwind CSS with the design tokens below set in `tailwind.config.ts`.
- Framer Motion for page turns, prints developing and receipts printing.
- No three.js. All the texture comes from CSS, SVG and type.
- API base URL from `import.meta.env.VITE_API_URL`, defaulting to
  `http://localhost:8000`. CORS is already open on the server.
- Fonts from Google Fonts:
  - **Playfair Display** (900 and italic) for the masthead and headlines.
  - **Limelight** for Art Deco section openers. Use it sparingly.
  - **EB Garamond** for body text and chat replies.
  - **Oswald** (500, uppercase, letter-spacing 0.12em) for small section labels.
  - **Courier Prime** for receipts, tags, prices, timestamps and the progress ticker.

### 2. Design tokens

```
--paper:        #F1E8D6   newsprint cream, the main background
--paper-deep:   #E6D9BF   panels, aged paper
--ink:          #1B1712   text, rules, line art
--ink-soft:     #4A4036   secondary text
--oxblood:      #8B2420   primary accent: section labels, CTA stamps, "turn the page"
--mustard:      #C8963E   secondary accent: budget meter, highlights (from Seeing Double)
--denim:        #3E5A73   links, "from your closet" stamps
--sage:         #7D8A6A   success / thumbs up
--darkroom:     #15110D   Studio backdrop around the paper, darkroom panels
--receipt:      #FBF8F1   thermal-receipt white
```

Texture and detail:

- Paper grain over the whole page: a fixed SVG `feTurbulence` noise layer at
  about 6% opacity with `mix-blend-mode: multiply`.
- Product and closet photos get a slight sepia and contrast filter that goes
  back to full colour on hover. When a photo is selected it shows in full colour.
- Rules: 1px ink for column dividers, and a double rule (3px plus 1px) under
  the masthead.
- Corners are square. The only rounded shapes are circular rubber stamps.
- Shadows look like paper on a desk: `0 1px 0 #0001, 0 12px 24px -12px #0004`.
- Respect `prefers-reduced-motion`. Without motion, the page turn becomes a
  crossfade and the printing and developing animations are switched off.

### 3. Landing page (`/`): "The Panache Gazette"

The whole page is a single sheet of newsprint on the `--darkroom` desk, like
the Fiorinda reference. It's responsive: three columns on desktop, one column
on mobile.

1. **Masthead.** Top left: `Nº 001` and today's date, rendered live, in Oswald.
   Centre: a small round oxblood emblem with "EST. 2026". Top right, in tiny
   uppercase: "THE DAILY PAPER OF A VERY SMALL SECONDHAND ATELIER · NEW YORK".
   Below that, the title **The Panache Gazette** in Playfair Display 900 with
   an italic "*the*", and a double rule under it.
   Nav row: `FRONT PAGE · THE CLOSET · THE HUNT · THE FITTING · THE FINE PRINT`
   (anchor links), and on the right an oxblood stamp button **ENTER THE STUDIO**.
2. **Front page, in three columns.**
   - Left column, "STYLE DESK": the short essay *"Your closet already has
     half the outfit."* with a drop cap, plus a boxed "OPENING HOURS" panel
     that reads "Always open · No login · Your closet keeps 10 pieces".
   - Centre column, the lead story: the headline **"Re-dressed, not re-bought."**
     and the italic kicker *"Your wardrobe, re-styled with secondhand finds."*
     Under it, a line-art SVG of a boutique storefront with a striped awning,
     a clothes rack in the window and a little sign reading "HOUSE OF PANACHE".
     Then "Continued in the Studio →".
   - Right column, "TODAY'S FORECAST": a dotted price list in Fiorinda's
     "specials" style. Make the items playful, for example *Denim, 40% chance*,
     *Leather, light showers*, *Y2K, heatwave*. Below it, a boxed note:
     "AVVISO · We never buy for you. Every find links to the real shop."
3. **Turn-the-page corner.** In the bottom-right corner there's a curled paper
   corner with *"turn the page, step inside →"* in handwritten-style italic.
   Hovering lifts the curl. Clicking it, or the ENTER THE STUDIO stamp, plays
   a page-turn animation (rotate on Y from the left edge, about 900ms) and
   then routes to `/studio`.
4. **"HOW IT WORKS" (`#the-closet`, `#the-hunt`, `#the-fitting`).** Four
   newspaper columns, each with a small line-art icon. The copy follows what
   the backend really does:
   1. *Bring your closet.* Photograph up to 10 pieces and the agent tags each
      one with a category, type, colour and style. You can fix any tag.
   2. *Name the occasion.* Tell it what you need, your budget for the whole
      outfit, and your size.
   3. *We hunt secondhand.* It searches a live Shopify catalog for
      secondhand pieces, keeps only real store links, and stays under your
      budget.
   4. *Get dressed.* Outfits mix what you own (free) with finds to buy, each
      with a printed receipt. Give a thumbs up or down and it learns.
5. **"THE ERAS OF STYLE".** Based on the Timah reference: five figures in
   flat retro colour on a dotted horizon line, labelled *60s Mod*,
   *70s Boho*, *80s Power*, *90s Grunge* and *Y2K*. Each has a two-word
   caption in Courier. Clicking a figure goes to
   `/studio?prompt=<encoded prompt>`, which fills in the composer, for example
   "Put together a 70s boho outfit for a weekend market". Add a "PIXEL / INK"
   toggle under the row that switches the figures between an 8-bit and a
   line-art rendering. It's just a style flourish.
6. **"A SPECIMEN FROM THE STUDIO".** A static example built with the exact
   shapes the API returns, so it looks just like the real Studio: one outfit
   spread with two closet polaroids, one secondhand listing card and a
   printed receipt. On top of a sepia photo band (as in Wayfern), show three
   chat bubbles that animate in: user *"something y2k for brunch, under $50"*,
   then a ticker line *"Searching for secondhand pieces…"*, then the agent
   *"Paired your low-rise jeans with a $24.49 baby tee from Ragstock."*
7. **"THE FINE PRINT" (`#the-fine-print`).** Small promises from the system
   prompt, set as a classifieds column: *We never buy anything. We only link
   to the store.* *Prices and links are copied from the shop, never typed by
   the AI.* *We talk about style, fit and price. Never your body.* *Delete
   everything we know about you in one click.*
8. **Footer.** A classifieds grid ("WANTED: one good jacket. Apply within.")
   and the line "COMS 4995 · Agentic Divas.exe".

### 4. The Studio (`/studio`): "The Atelier"

The Studio is a workroom on a dark desk (`--darkroom`) with three paper panels
on it. It has to feel like the inside of the newspaper: same type and same
rules, just denser.

**First visit, the library card.** If `localStorage` has no
`panache_user_id`, show a centred paper card titled "ATELIER MEMBERSHIP CARD"
with a single field, "Name on the card". Turn the name into a slug, add a
4-character random suffix (`mansi-7f3a`), store it as `panache_user_id`, and
stamp the card "ADMITTED" in oxblood. The header shows the name and a
"Not you? Switch card" link that clears the stored id. The id is the only
identity there is. There's no login, and the same id means the same closet.

Layout (desktop ≥1200px: 300px / flexible / 300px. Tablet: the two side
panels become slide-over drawers. Mobile: one column with a bottom tab bar
labelled *Wardrobe · Fitting Room · My Card*):

#### 4a. Left panel: "THE WARDROBE" (closet)

- Header: "THE WARDROBE" plus a hanger counter, `7 / 10 hangers`. The closet
  can hold 10 pieces at most.
- A contact sheet of frames in a 2-column grid. Each frame shows the photo from
  `API + item.photo_url`, a frame number (`07A`), and a Courier caption with
  `color type` and the category tag. When `photo_url` is null, show a line-art
  garment icon for that category. Empty slots up to 10 show a dashed empty
  hanger.
- Clicking a frame opens the **Tag Card** popover, a manila shipping tag on
  string:
  - `category` is a select with exactly `top, bottom, dress, outerwear, shoes,
    bag, accessory`.
  - `type`, `color` and `description` are text fields, and `style_tags` is a
    chip input.
  - **Save** sends `PATCH /closet/{user_id}/{item_id}` with only the changed
    fields, then replaces the item with the response.
  - **Remove from closet** sends `DELETE /closet/{user_id}/{item_id}` after a
    confirm: *"Take this off the rack?"*
  - A 400 response (bad category) or 404 shows inline on the tag.
- **The Darkroom drop zone** sits under the grid: *"Develop new pieces. Drop
  photos, one garment each."* It accepts drag-drop or a file picker.
  See §5 for upload rules. Dropped photos go into the composer as pending
  attachments with the intent **Closet**. When the closet has 10 items, the
  zone is disabled and reads "The rack is full. Remove a piece to add more."

#### 4b. Centre panel: "THE FITTING ROOM" (chat)

- A thread on paper. User messages are right-aligned slips with
  typewriter-style Courier text. Agent replies are left-aligned columns in
  EB Garamond, each with a small "THE STYLIST" byline and a timestamp.
  Render the reply as plain text with paragraphs. The backend strips made-up
  links, so don't auto-link anything in it.
- **The Dispatch ticker (live progress)** appears under the latest user
  message while the request runs. Each `tool_start` event adds a line in
  Courier with a blinking cursor, showing `event.label`, for example
  "Searching for secondhand pieces…". On `tool_end`, the line gets a small
  stamp: a sage **✓ DONE** if `ok`, or an oxblood **✗ SNAG** if not. A snag
  doesn't stop the request, because the agent carries on. Labels come from
  `PROGRESS_LABELS`:
  *Reading your style · Reading your closet · Saving your closet ·
  Remembering your closet and preferences · Searching for secondhand pieces ·
  Ranking listings · Putting outfits together · Saving your feedback.*
  When a closet upload is being read, the matching pending thumbnails play
  the "developing" animation (sepia to colour, about 2s, looping) until the
  result arrives.
- **Outfit spreads.** For each entry in `result.outfits`:
  - A kicker line in Courier (`OUTFIT 1 · LOOK BOOK`) and the title in
    Playfair italic, followed by the `why` text in Garamond.
  - **From your closet:** polaroids for each of `outfit.closet_items`, with a
    denim stamp reading "FROM YOUR CLOSET · FREE". These items don't include
    `photo_url`, so look the photo up by `item_id` in the latest
    `result.closet`.
  - **To buy:** a listing card for each of `outfit.listings`. Show
    `image_url` (or a hatched placeholder if it's missing), `title`, `seller`,
    the price in Courier as `$24.49` (print `price` exactly as given, with
    two decimals, and never round it), `condition` as small tags
    ("SECONDHAND"), and a size badge:
    - when `size_status === "match"`, a sage badge reading "SIZE S ✓"
    - when `size_status === "unverified"`, a mustard badge reading
      "SIZE ? CHECK SHOP"
    - with no `size_status`, no badge.
    If `available === false`, put a diagonal "SOLD" stamp over the card. The
    button **VISIT THE SHOP ↗** opens `url` in a new tab with
    `rel="noopener noreferrer"`. Hide the button if `url` is missing or isn't
    `http(s)`. A listing with `source === "fallback_dataset"` gets a "SAMPLE"
    watermark and no shop button.
  - **The receipt** is a narrow thermal slip with zig-zag torn edges that
    prints downward (height 0 to auto, about 600ms). It lists one line per
    listing (`title …… $price`), closet pieces as `(your closet) …… $0.00`,
    a dashed rule, `TOTAL $total_price`, and when `budget_max` is set,
    `BUDGET $budget_max` and `CHANGE $budget_max − total_price`. Finish with
    a decorative SVG barcode and "THANK YOU · KEEP THIS SLIP". Beside it, the
    **budget meter** is a small glass that fills with mustard to
    `total_price / budget_max`.
  - **Feedback.** Two stamps, *♥ KEEP IT* and *✗ NOT FOR ME*, plus an optional
    "Add a note" field. Clicking one sends `POST /feedback` with
    `{user_id, rating: "up"|"down", outfit_title: outfit.title,
    listing_ids: outfit.listings.map(l => l.id), titles:
    outfit.listings.map(l => l.title), note}`. If the outfit has no listings,
    send the closet item descriptions as `titles`, because the API rejects a
    request with no `listing_ids`, `titles` or `note`. When it succeeds, the
    pressed stamp "thunks" (scale 1.15 to 1, with a slight rotation) and stays
    inked. Disable the buttons while the request is in flight. The server
    already ignores double clicks within 2 minutes. Users can also give
    feedback in plain words ("not outfit 2, show me something else"), and the
    agent saves it itself.
- **Empty outfits.** If `outfits` is empty but `listings` isn't, show the
  listings as a "LOOSE FINDS" grid using the same listing card. If both are
  empty, the agent is probably asking a follow-up question, so just show
  `reply`.
- **Notices** go above the reply as pinned paper notes:
  - `search_source === "fallback_dataset"`: an oxblood note reading
    "WIRE DOWN: the live catalog didn't answer, so these are sample listings."
  - `hit_tool_limit`: a quiet note reading "The stylist ran out of errands for
    this one. Ask again to keep going."
  - `upload_errors[]`: one line per entry, `Photo {position} skipped:
    {reason}`.
  - `closet_photo_errors[]`: one line per entry with `reason`, plus a
    **Retake / re-upload** button that reopens the file picker.
  - The reply text already repeats these notices, so keep the notes compact.
- **The composer**, pinned at the bottom of the panel:
  - A textarea with the placeholder *"What's the occasion?"*. Enter sends and
    Shift+Enter adds a newline.
  - A paperclip button opens the file picker. Attached photos show as small
    prints above the input, each with an ✕. Above the prints is a two-way
    toggle, **Closet pieces** or **Moodboard**. The backend reads intent from
    the message text, so when the user's text doesn't already say it, the
    client adds "Add these to my closet." for Closet, or "This is my
    moodboard." for Moodboard. Set each image's `id` to a readable name like
    `photo1`.
  - Inline fields, **Budget for the whole outfit ($)** and **Size**. They're
    pre-filled from `GET /users/{id}` → `preferences`. Send both on every
    message (see §5).
  - Quick-reply chips under the last answer: *Show me more · Something else ·
    More formal · Use my jeans instead · No budget*. Clicking one sends that
    text.
  - **New fitting**, in the panel header, clears the thread and `history`.
    Use it when the topic changes, because "show me more" only applies within
    the same conversation (the server matches on the chat's first user
    message).
  - `?prompt=` from the landing-page Eras pre-fills the textarea without
    sending it.

#### 4c. Right panel: "MY CARD" (profile and preferences)

- Loads `GET /users/{user_id}` on mount and after every chat result.
- **Style profile**: `style_profile.summary` in italic Garamond,
  `style_profile.tags` as stamped chips, and `style_profile.colors` as round
  fabric swatches. Map common colour words to hex and fall back to a
  hatched swatch with the word on it. If `style_profile` is null, show
  *"No portrait yet. Send a moodboard or a few closet photos."*
- **Measurements**: the same budget and size fields as the composer (one
  shared state).
- **The Ledger**: a list of `feedback` entries, newest first, each showing ♥
  or ✗, `outfit_title`, `titles.join(", ")`, `note`, and the date from `at`
  (unix seconds).
- **Burn the file**: a red button that sends `DELETE /users/{user_id}` after a
  typed confirmation ("type DELETE"). On success, clear `localStorage` and go
  back to the membership card.

### 5. How to call the API (this has to be exact)

```ts
type Category = "top"|"bottom"|"dress"|"outerwear"|"shoes"|"bag"|"accessory";
interface ClosetItem { item_id: string; category?: Category; type?: string; color?: string;
  style_tags?: string[]; description?: string; image_id?: string; photo_url?: string | null; }
interface Listing { id: string; title: string; price: number; currency: "USD";
  image_url?: string; url?: string; seller?: string; condition?: string[];
  available?: boolean; source: "shopify" | "fallback_dataset";
  size?: string; size_status?: "match" | "unverified"; }
interface Outfit { title: string; why: string; closet_items: ClosetItem[];
  listings: Listing[]; total_price: number; budget_max: number | null; }
interface ChatResult { reply: string; outfits: Outfit[]; listings: Listing[];
  search_source: "shopify" | "fallback_dataset" | null;
  trace: { tool: string; args: object; ok: boolean }[]; hit_tool_limit: boolean;
  closet: ClosetItem[];
  upload_errors?: { position: number; image_id: string; reason: string }[];
  closet_photo_errors?: { image_id: string; reason: string }[]; }
type StreamEvent =
  | { type: "tool_start"; tool: string; label: string }
  | { type: "tool_end"; tool: string; ok: boolean }
  | ({ type: "result" } & ChatResult)
  | { type: "error"; message: string };
```

| Action | Call |
|---|---|
| Health check (show "Wire down" in the header if it fails) | `GET /health` |
| Send a message | `POST /chat/stream`, with `POST /chat` as the non-streaming fallback |
| Load the profile | `GET /users/{id}` → `{style_profile, preferences, feedback, closet}` |
| Delete all data | `DELETE /users/{id}` |
| Closet | `GET /closet/{id}`, `PATCH /closet/{id}/{item_id}`, `DELETE /closet/{id}/{item_id}` |
| Closet photo | `GET /closet/{id}/{item_id}/photo` (`photo_url` is relative, so prefix the API base) |
| Feedback | `POST /feedback` |

**Request body for `/chat/stream`:**

```json
{"user_id": "mansi-7f3a", "message": "...", "budget_max": 50, "size": "S",
 "history": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
 "images": [{"id": "photo1", "data": "data:image/jpeg;base64,..."}]}
```

- `history` is every earlier turn in this fitting, as plain text, with only
  the `user` and `assistant` roles. The server keeps the last 20. After each
  result, append the user's message and `result.reply`.
- **Budget and size semantics.** Always send both fields. An empty box is
  sent as `null`, which clears the saved value. `budget_max` must be > 0, so
  validate on the client and block 0 or negative numbers (the server returns
  422 for them). Size accepts a list such as `"XS, S"`. The budget covers the
  whole outfit, not each item.
- **Reading the stream.** `EventSource` can't send a POST, so use `fetch` and
  `res.body.getReader()`. Decode with `TextDecoder`, buffer the text, split
  on `"\n\n"`, strip the `data: ` prefix, and `JSON.parse` each event. Stop
  at `result` or `error`. If the stream drops without either, show "The line
  went dead. Try again." and keep the user's text in the composer.
- **HTTP errors.**
  - `400` before streaming starts, with `detail.upload_errors`, means every
    photo was rejected. Show each reason on its thumbnail and keep the
    message text.
  - `400` with string `detail`, for example "at most 10 images per message".
  - `422` means a validation error, such as a bad budget.
  - `502` means the agent failed. Show "The stylist stepped out. Try again."
- **Images, checked on the client before upload.**
  - At most 10 per message.
  - Only JPEG, PNG or WebP. Reject HEIC with the hint "export it as JPEG
    first".
  - No animated images.
  - Downscale on a canvas so the longest side is 2048px, re-encode as JPEG at
    quality 0.85, and keep each file under about 6 MB of base64.
  - Send them as `data:image/jpeg;base64,...` data URLs.
- **After each result**, replace the wardrobe with `result.closet`, then
  refetch `GET /users/{id}` so the style profile and ledger stay current.

### 6. Motion

| Moment | Animation |
|---|---|
| Landing to Studio | Page turn from the left edge, the sheet rotating on Y with a shadow sweep, about 900ms |
| Closet photo being read | Developing: `filter: sepia(1) brightness(.4)` to none, looping while pending |
| Outfit arrives | The spread opens from the centre line (047r), then the receipt prints |
| Ticker line | Typewriter reveal at 18ms per character, blinking `▍` cursor |
| Feedback | Rubber-stamp thunk |
| Hovering a frame or card | Lifts 2px, and sepia drops away to full colour |

### 7. File layout

```
frontend/
  index.html
  src/
    main.tsx, App.tsx                 routes: "/" Landing, "/studio" Studio
    lib/api.ts                        typed client, streamChat(), all endpoints above
    lib/images.ts                     validate, downscale, encode to data URL
    lib/user.ts                       panache_user_id in localStorage
    styles/tokens.css                 CSS variables, grain, rules
    landing/Masthead.tsx FrontPage.tsx HowItWorks.tsx Eras.tsx Specimen.tsx FinePrint.tsx PageCorner.tsx
    studio/MembershipCard.tsx Wardrobe.tsx TagCard.tsx Darkroom.tsx
    studio/FittingRoom.tsx Dispatch.tsx OutfitSpread.tsx ListingCard.tsx Receipt.tsx BudgetGlass.tsx
    studio/Composer.tsx MyCard.tsx Ledger.tsx
```

### 8. Done means every one of these works

- [ ] The landing page renders, the page corner and the stamp go to `/studio`,
      and each Era opens the Studio with its prompt filled in.
- [ ] First visit asks for a name and stores `panache_user_id`, and "Switch
      card" resets it.
- [ ] Sending a message streams live ticker lines, then shows the reply.
- [ ] Uploading 2 closet photos with "Closet pieces" selected adds them to the
      Wardrobe with photos, and the counter updates.
- [ ] A non-clothing photo shows its `closet_photo_errors` reason and the
      re-upload button. A HEIC file is rejected before upload.
- [ ] Editing a tag saves through PATCH and survives a page reload. Deleting
      a piece removes it.
- [ ] With 10 pieces, the Darkroom is disabled.
- [ ] Outfit spreads show closet polaroids with photos, listing cards with
      exact prices, shop links that open the real store, size badges, and a
      receipt whose TOTAL equals `total_price`.
- [ ] A budget of $40 keeps every outfit total ≤ $40, and the meter fills to match.
- [ ] Clearing the budget box sends `null`, and the saved value is cleared in
      My Card.
- [ ] "Show me more" returns different listings in the same fitting. "New
      fitting" resets the history.
- [ ] Thumbs up or down saves and shows in the Ledger. A down-voted listing
      ranks lower next time.
- [ ] Sample-data, tool-limit and upload-error notices all display.
- [ ] Moodboard upload fills the Style profile panel (tags, colours, summary).
- [ ] "Burn the file" deletes the user and returns to the membership card.
- [ ] It works at 375px wide and with reduced motion turned on.

---

## Running it

```bash
# backend (from the repo root)
PANACHE_FAKE_LLM=1 uvicorn server:app --reload --port 8000   # no OpenAI key, real catalog search
uvicorn server:app --reload --port 8000                       # real model, needs OPENAI_API_KEY in .env

# frontend
cd frontend && npm install && npm run dev                     # http://localhost:5173
npm run build                                                 # type-check + production build into dist/
```

The frontend calls `http://localhost:8000` by default. To point it somewhere
else, set `VITE_API_URL` (for example in `frontend/.env.local`).

Layout of the code:

```
src/
  App.tsx                 routes and the page-turn transition
  lib/api.ts              typed client for every endpoint, streamChat() reads the SSE stream
  lib/images.ts           checks type, HEIC and animation, downscales to 2048px, encodes JPEG
  lib/user.ts             the membership card id in localStorage
  components/             OutfitSpread, ListingCard, Receipt + BudgetGlass, GarmentIcon
  landing/                Landing (masthead, front page, how it works, specimen, fine print), Eras, art
  studio/                 Studio (state), MembershipCard, Wardrobe + TagCard, FittingRoom, MyCard
```

The fake model always runs the same script: search "y2k top" with a $50
budget, rank, recommend, and answer. It ignores what you type, so use it to
check the ticker, outfit spreads, receipts and feedback. Closet uploads, the
style profile and real conversation need the real model.
