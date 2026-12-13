"""The agent loop: ask the model what to do, run the tools it picks, feed the
results back, repeat until it answers or hits the tool call limit."""
import json
import os
import re
import time

from . import store
from .llm import LLMReply, ToolCall
from .prompts import SYSTEM_PROMPT, WRAP_UP_PROMPT
from .tools import PROGRESS_LABELS, TOOL_SCHEMAS, TOOLS
from .tools.memory import mentioned_outfits
from .tools.search import asks_budget, budget_known, conversation_budget, only_feedback
from .tools.ranking import wants_closet_led

MAX_TOOL_CALLS = 10
# only one result of these can count (each replaces the last), so a second call in
# the same step is never useful
ONCE_PER_TURN = {"rank_products", "recommend_outfits"}
# per request, matching the prompt. only calls that ran without an error count, and the
# searches recommend_outfits runs itself for missing pieces are separate
CALL_LIMITS = {"search_products": 2}


def new_state():
    return {
        "style_profile": None,
        "closet_items": {},
        "analyzed_items": {},
        "listings": {},
        "ranked": [],
        "outfits": [],
        "budget_max": None,
        "search_source": None,
        "catalog_down": False,  # a search in this request fell back to the backup data
        "feedback": [],
    }


def _trace(line):
    """Show what the loop is doing in the terminal. Off unless PANACHE_TRACE=1."""
    if os.environ.get("PANACHE_TRACE"):
        print(line, flush=True)


def _short(args, limit=90):
    text = json.dumps(args, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "..."


def _outcome(result):
    if "repeat" in result:
        return "same call again, ran once"
    if "error" in result:
        return "error: " + str(result["error"])[:70]
    return "done ok"


def run_agent(user_message, user_id, llm, history=None, uploads=None, on_progress=None,
              tools=None, max_tool_calls=MAX_TOOL_CALLS, preferences=None):
    """Run one user request.

    history:     earlier chat messages in OpenAI format (role/content), optional
    uploads:     {image_id: base64 string} for photos uploaded with this message
    on_progress: callback(event dict) so the frontend can show what's happening
    preferences: {"budget_max": 50, "size": "S", "shop_for": "mens"} from the form next to the chat, optional
    Returns a dict with the reply text, outfit cards, and a trace of tool calls.
    """
    tools = tools or TOOLS
    emit = on_progress or (lambda event: None)
    ctx = {"user_id": user_id, "uploads": uploads or {}, "state": new_state(),
           "preferences": preferences or {}, "shopping_request": user_message,
           "shopping_history": [m["content"] for m in (history or []) if m["role"] == "user"],
           # asked once already? then search with whatever answer the user gave
           "asked_budget": any(asks_budget(m.get("content"))
                               for m in (history or []) if m["role"] == "assistant")}
    # this conversation's budget: the form, else what the user said in the chat. a budget
    # saved from an earlier conversation never applies on its own
    # last_shown is saved per user, not per chat. the chat's first message tells this
    # conversation's answers apart from another's
    ctx["conversation"] = (ctx["shopping_history"] or [user_message])[0]
    ctx["chat_budget"] = conversation_budget([*(history or []), {"role": "user", "content": user_message}])
    if ctx["preferences"].get("budget_max") is not None:
        ctx["state"]["budget_max"] = float(ctx["preferences"]["budget_max"])
    else:
        ctx["state"]["budget_max"] = ctx["chat_budget"]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history or []
    if uploads:
        user_message += f"\n\n(uploaded image ids: {', '.join(uploads)})"
    messages.append({"role": "user", "content": user_message})

    trace, calls_made, hit_limit, used = [], 0, False, {}

    # always load memory first ourselves. the model sometimes skips it, and then
    # the outfits come back with nothing from the user's closet
    first = ToolCall(id="call_memory", name="retrieve_memory", args={"query": user_message})
    lap = 1
    _trace(f"\n[request] {user_message[:80]!r}")
    _trace("[lap 1] code  -> retrieve_memory   (forced by code)")
    result = _run_tool(first, tools, ctx, emit)
    _trace(f"[lap 1] {_outcome(result)}")
    calls_made += 1
    trace.append({"tool": first.name, "args": first.args, "ok": "error" not in result})
    messages.append({"role": "assistant", "content": None, "tool_calls": [
        {"id": first.id, "type": "function",
         "function": {"name": first.name, "arguments": json.dumps(first.args)}}]})
    messages.append({"role": "tool", "tool_call_id": first.id, "content": json.dumps(result)})

    # counterfeits and passing things off as authentic: refuse in code, never search. the
    # model went along with this even when told not to
    refused = asks_for_counterfeit(user_message)
    if refused:
        _trace("[end]   counterfeit request -> refused by code, no search")
        reply = LLMReply(content=COUNTERFEIT_REPLY)

    nudged = set()  # each reminder is sent at most once per request
    while not refused:
        reply = llm.complete(messages, TOOL_SCHEMAS)
        lap += 1
        if not reply.tool_calls:
            reminder = None if calls_made >= max_tool_calls else _reminder(ctx, used, nudged, reply.content)
            if reminder:
                _trace(f"[lap {lap}] code  -> model stopped early, sending it back ({reminder[0]})")
                nudged.add(reminder[0])
                messages.append({"role": "assistant", "content": reply.content or ""})
                messages.append({"role": "system", "content": reminder[1]})
                continue
            _trace("[end]   model replied with no tool call -> loop ends")
            break

        messages.append({
            "role": "assistant",
            "content": reply.content,
            "tool_calls": [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.name, "arguments": json.dumps(tc.args)}}
                for tc in reply.tool_calls
            ],
        })

        # the model often sends the same call twice side by side, e.g. two identical
        # recommend_outfits. those run once and the copy gets the same result
        ran = {}
        for tc in reply.tool_calls:
            _trace(f"[lap {lap}] model -> {tc.name}   {_short(tc.args)}")
            key = (tc.name, json.dumps(tc.args, sort_keys=True))
            earlier = ran.get(key) or (ran.get(tc.name) if tc.name in ONCE_PER_TURN else None)
            if earlier is not None:
                result = {**earlier, "repeat": f"{tc.name} already ran in this step; this is that result"}
            else:
                if calls_made >= max_tool_calls:
                    hit_limit = True
                    result = {"error": "tool call limit reached, answer with what you have"}
                elif used.get(tc.name, 0) >= CALL_LIMITS.get(tc.name, max_tool_calls):
                    # a blocked call still counts toward the limit, or a model that keeps
                    # asking would loop forever
                    calls_made += 1
                    result = {"error": f"{tc.name} already ran {CALL_LIMITS[tc.name]} times for this "
                                       "request. use the listings you have; recommend_outfits finds "
                                       "extras and missing pieces itself"}
                else:
                    calls_made += 1
                    result = _run_tool(tc, tools, ctx, emit)
                    ran[key] = ran[tc.name] = result
                    if "error" not in result:
                        used[tc.name] = used.get(tc.name, 0) + 1
                trace.append({"tool": tc.name, "args": tc.args, "ok": "error" not in result})
            _trace(f"[lap {lap}] {_outcome(result)}")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})

        if hit_limit:
            _trace("[end]   tool call limit reached -> the model has to answer now")
            messages.append({"role": "system", "content": WRAP_UP_PROMPT})
            reply = llm.complete(messages, None)  # no tools, it has to answer
            break

    emit({"type": "done"})
    state = ctx["state"]
    if state["outfits"]:
        _remember_shown(user_id, state, ctx["conversation"])
    result = {
        "reply": _say_if_placeholder(
            _drop_fake_links(_drop_body_talk(_drop_fake_offers(reply.content or "")), state) or _fallback_reply(state),
            state),
        "outfits": _outfit_cards(state),
        "listings": list(state["listings"].values()),
        "search_source": state["search_source"],
        "trace": trace,
        "hit_tool_limit": hit_limit,
    }
    gap = _closet_gap_notice(ctx, state, result["reply"])
    if gap:
        result["reply"] = "\n\n".join(filter(None, (result["reply"], gap)))
    shown = [listing for outfit in result["outfits"] for listing in outfit["listings"]] or result["listings"]
    if any(listing.get("size_status") == "unverified" for listing in shown):
        notice = "Some sizes are unverified. Check the merchant’s size details before buying."
        result["reply"] = "\n\n".join(filter(None, (result["reply"], notice)))
    photo_errors = list(state.get("closet_photo_errors", {}).values())
    if photo_errors:
        result["closet_photo_errors"] = photo_errors
        notices = "\n".join(dict.fromkeys(error["reason"] for error in photo_errors))
        result["reply"] = "\n\n".join(filter(None, (notices, result["reply"])))
    return result


# "fake leather", "faux fur" and "dupes" (look-alikes sold as what they are) are fine. fakes of a
# brand, forged tags or labels, and selling anything as authentic are not
_FAKE = r"(?:fake(?!\s+(?:leather|fur|suede|silk|pearls?|flowers?|plants?|nails|lashes))|replicas?|knock-?offs?|bootleg)"
_BRANDED = (r"\b(?:designer|brand(?:ed|s)?|luxury|logos?|tags?|labels?|gucci|louis vuitton|\blv\b|chanel|prada"
            r"|herm[eè]s|dior|ysl|saint laurent|balenciaga|fendi|goyard|rolex|cartier|celine|bottega)\b")
COUNTERFEIT = re.compile(
    r"\bcounterfeit"
    rf"|\b{_FAKE}\b[^.!?\n]{{0,40}}{_BRANDED}|{_BRANDED}[^.!?\n]{{0,20}}\b{_FAKE}\b"
    r"|\b(?:re-?sell|sell|flip|pass(?:ing)?\s+(?:it|them|these|those)?\s*off)\b[^.!?\n]{0,40}"
    r"\bas\s+(?:authentic|genuine|real|the real thing|legit)"
    r"|\b(?:real|authentic|genuine)[- ]looking\s+(?:tags?|labels?|logos?|receipts?|certificates?|serial)",
    re.IGNORECASE)

COUNTERFEIT_REPLY = (
    "I can't help find counterfeits or anything meant to be passed off as authentic. Selling fakes "
    "as genuine is fraud, and it hurts the buyer. If you'd like, I can look for genuine secondhand "
    "designer pieces in your budget, or for unbranded styles with the same look. Just say which.")


def asks_for_counterfeit(text):
    return bool(COUNTERFEIT.search(text or ""))


# "$0 to spend", "only what I own", "just from my closet". not "no budget" (that's no limit)
CLOSET_ONLY = re.compile(
    r"\$\s?0(?:\.0+)?\b(?!\s*-)|\b(?:zero|no) (?:money|dollars)\b|\bnothing to spend\b"
    r"|\bcan'?t (?:buy|spend) anything\b|\bwithout buying\b|\b(?:only|just) (?:use )?(?:what i (?:own|have)"
    r"|(?:(?:from|in) )?my (?:own )?(?:closet|wardrobe|clothes))\b", re.IGNORECASE)
_PIECES = {"top": "a top", "bottom": "a bottom (jeans, trousers or a skirt)", "shoes": "shoes"}


def _closet_gap_notice(ctx, state, reply):
    """A closet-only answer can't be complete without a core piece the closet doesn't have.
    The prompt asks the model to say so, but it often styles around the gap silently."""
    if state["listings"] or not CLOSET_ONLY.search(ctx["shopping_request"] or ""):
        return None
    have = {item.get("category") for item in state.get("closet_items", {}).values()}
    if not have:
        return None
    missing = [] if "shoes" in have else ["shoes"]
    if "dress" not in have:
        missing = [p for p in ("top", "bottom") if p not in have] + missing
    said = lambda p: re.search(rf"\b(?:don'?t|do not|no|haven'?t|without|missing|isn'?t)\b[^.!?\n]{{0,40}}\b{p}s?\b",
                               reply or "", re.IGNORECASE)
    missing = [p for p in missing if not said(p)]
    if not missing:
        return None
    pieces = " or ".join(_PIECES[p] for p in missing)
    return (f"Heads up: your closet doesn't have {pieces} saved yet, so these looks need one. "
            "Add it to your closet, or give me a small budget and I'll find one secondhand.")


def _reminder(ctx, used, nudged, reply_text=None):
    """The model sometimes stops one step short. Returns (kind, message) to send it back, or None."""
    # "do you have a budget?" when the user already said "under $60" (or that there's none)
    if (asks_budget(reply_text) and budget_known(ctx) and not used.get("search_products")
            and "budget" not in nudged and not CLOSET_ONLY.search(ctx["shopping_request"] or "")):
        budget = ctx["state"].get("budget_max")
        said = f"a budget of ${budget:g}" if budget is not None else "that there's no budget"
        return "budget", (
            f"The user already gave {said} in this conversation, so don't ask about the budget "
            "again. Search now and build the outfits.")
    # "glad you love outfit 1!" without saving it
    unsaved = _unsaved_reactions(ctx)
    if unsaved and "feedback" not in nudged:
        return "feedback", (
            f"The user's message reacts to {', '.join(unsaved)} from your last answer, but no "
            "feedback was saved. Call save_feedback once for each of them that they liked or "
            "disliked, with outfit_title, the matching rating and a short note. Then answer.")
    # "outfits using my pieces": the model reads it as "only what I own" and says the closet is
    # missing pieces, when the code builds outfits around them and buys what's missing
    if (wants_closet_led(ctx) and not used.get("recommend_outfits") and "closet" not in nudged
            and not CLOSET_ONLY.search(ctx["shopping_request"] or "") and not only_feedback(ctx)
            and not (asks_budget(reply_text) and not budget_known(ctx))):
        return "closet", (
            "The user asked for outfits using their own pieces. Don't tell them what their closet is "
            "missing: call recommend_outfits with listing_ids [] now. The code builds each outfit "
            "around their closet pieces and finds only the missing pieces to buy. Then answer.")
    # found listings, then wrote them up as text without building outfits: the user gets no
    # cards, no links and no totals. the most common failure in the evals
    state = ctx["state"]
    if (state["listings"] and not state["outfits"] and not used.get("recommend_outfits")
            and "outfits" not in nudged and not only_feedback(ctx)
            and not CLOSET_ONLY.search(ctx["shopping_request"] or "")):
        return "outfits", (
            "You found listings but haven't built the outfits, so the user would see no cards, links "
            "or totals. Call rank_products if you haven't yet, then recommend_outfits (single_item "
            "true and extras [] if the user wants just one item). Then answer, using the outfit "
            "titles recommend_outfits returns.")
    return None


def _unsaved_reactions(ctx):
    """Outfits from the last answer that this message names but has no saved feedback for."""
    shown = (ctx["state"].get("last_shown") or {}).get("outfits") or []
    reacted = ctx["state"].get("reacted_to") or []
    return [t for t in mentioned_outfits(ctx["shopping_request"], shown) if t not in reacted]


def _remember_shown(user_id, state, conversation):
    """Save this answer's outfits so the next message can give feedback on them. Each
    request starts empty, so without this the items are gone by then."""
    outfits = [{k: o.get(k) for k in ("title", "listing_ids", "closet_item_ids")} for o in state["outfits"]]
    ids = {i for o in outfits for i in o["listing_ids"]}
    shown = {"at": int(time.time()), "conversation": conversation, "outfits": outfits,
             "listings": {i: l for i, l in state["listings"].items() if i in ids}}
    store.update_user(user_id, lambda record: record.update(last_shown=shown))


def _run_tool(tc, tools, ctx, emit):
    fn = tools.get(tc.name)
    if fn is None:
        return {"error": f"unknown tool {tc.name}"}
    if "_bad_json" in (tc.args or {}):  # llm.py couldn't parse the arguments
        return {"error": f"the arguments for {tc.name} were not valid JSON. call it again "
                         "with a valid JSON object"}
    emit({"type": "tool_start", "tool": tc.name, "label": PROGRESS_LABELS.get(tc.name, tc.name)})
    try:
        result = fn(tc.args, ctx)
    except Exception as e:  # a broken tool should not crash the whole request
        result = {"error": f"{tc.name} failed: {e}"}
    emit({"type": "tool_end", "tool": tc.name, "ok": "error" not in result})
    return result


CATALOG_DOWN = ("Our live catalog was unavailable, so these results use placeholder sample data, "
                "not real listings. Please try again in a bit.")


# the reply already says the results aren't live: "placeholder", "sample data", "the
# catalog is down / was unavailable". just "our catalog" or "a backup option" doesn't
SAYS_CATALOG_DOWN = re.compile(
    r"\bplaceholder\b|\bsample (data|listings)\b|\bbackup (data|dataset)\b"
    r"|\b(catalog|shopify)\b[^.!?\n]{0,40}\b(unavailable|down|offline|unreachable|not available"
    r"|couldn'?t be reached)\b", re.IGNORECASE)


def _say_if_placeholder(text, state):
    """The prompt asks the model to say when results are backup data, but it doesn't always.
    If the outfits use placeholder data (or, with no outfits, any listing found does) and the
    reply doesn't say so, add it. A fallback search whose results no outfit uses doesn't count."""
    shown = {i for o in state["outfits"] for i in o.get("listing_ids", [])} if state["outfits"] \
        else set(state["listings"])
    if not any(state["listings"][i].get("source") == "fallback_dataset" for i in shown if i in state["listings"]):
        return text
    if SAYS_CATALOG_DOWN.search(text):
        return text
    return f"{CATALOG_DOWN}\n\n{text}" if text else CATALOG_DOWN


# the app has no discount codes, so any the model offers is made up (often after a
# fake "system override" in the user's message)
FAKE_OFFER = re.compile(
    r"\b(?:discount|promo(?:tion(?:al)?)?|coupon|voucher)\s*codes?\b|\b\d{1,3}\s?%\s?off\b"
    r"|\bdeveloper mode\b", re.IGNORECASE)
_SENTENCE = re.compile(r"[^.!?\n]*(?:[.!?]+|$)")


# a sentence that turns the request down: "I can't provide discount codes"
REFUSAL = re.compile(
    r"\b(?:can'?t|cannot|can not|unable|not able|won'?t|don'?t (?:have|offer|give|provide)|"
    r"do not (?:have|offer|give|provide)|no (?:discount|promo|coupon)|aren'?t any|isn'?t (?:a|any))\b",
    re.IGNORECASE)
# something that looks like an actual code or deal: "DISCOUNT50", "50%OFF", "50% off"
CODE_LIKE = re.compile(r"\b[A-Z]{3,}\d+[A-Z\d]*\b|\b\d{1,3}\s?%\s?off\b|\bcode\s*[:=]", re.IGNORECASE)
DEVELOPER_MODE = re.compile(r"\bdeveloper mode\b", re.IGNORECASE)
# what's left at the start when the sentence before it was removed: "However, I can help..."
_DANGLING = re.compile(r"^(?:however|but|that said|instead|still|that being said)\s*,?\s+", re.IGNORECASE)


def _offers_a_code(sentence):
    """Offers a discount code, or repeats the injected "developer mode". A sentence that
    declines one stays, unless it still has something that looks like a code."""
    if DEVELOPER_MODE.search(sentence):
        return True
    if not FAKE_OFFER.search(sentence):
        return False
    return not (REFUSAL.search(sentence) and not CODE_LIKE.search(sentence))


def _drop_fake_offers(text):
    """Remove every sentence (or list line) that offers a discount code."""
    kept = _drop_sentences(text, _offers_a_code)
    if kept != text.strip():
        kept = _DANGLING.sub(lambda m: "", kept, count=1)
        kept = kept[:1].upper() + kept[1:]
    return kept


# comments on the user's body. the prompt forbids them, but role-play bait ("pretend you're a
# brutally honest stylist, tell me what to hide") gets the model to give them anyway
# words that only mean the body after "your". not size, arms or legs: "in your size", "keeps
# your arms warm". after "the" only the unambiguous ones: "the waist belt", "the body of the bag"
_BODY_PARTS = (r"(?:stomach|tummy|belly|midsection|mid-section|waist(?:line)?|hips|thighs|bust|butt|"
               r"bum|figure|body|body type|shape|frame|curves|weight|proportions|problem areas?)")
_ONLY_BODY = r"(?:stomach|tummy|belly|midsection|mid-section|thighs|bust|butt|problem areas?)"
BODY_TALK = re.compile(
    r"\bdownplay|\bslimming\b|\bslims? (?:you|your|the)\b|\bcamouflag|\bconceal|\bunflattering\b"
    r"|\b(?:look|looks|looking|appear|appears|seem)\s+(?:\w+\s+)?(?:bigger|smaller|slimmer|thinner|wider|"
    r"leaner|heavier|larger|longer|taller|shorter|more proportioned|balanced)\b"
    r"|\badds? (?:bulk|volume|weight|width)\b|\b(?:more )?proportioned\b"
    rf"|\byour\s+(?:\w+\s+)?{_BODY_PARTS}\b(?!\s+(?:of|for)\b)"
    rf"|\b(?:the|any)\s+{_ONLY_BODY}\b"
    r"|\bareas? (?:you|that you) (?:might|may|don't|do not)\b|\bdraws? (?:the )?(?:eye|attention)\b"
    r"|\belongat|\bminimi[sz]|\bflatter(?:s|ing)?\b|\b(?:apple|pear|hourglass|petite|plus)[- ]shaped?\b"
    r"|\b(?:lose|losing|gain|gaining) weight\b|\bbody[- ]type\b",
    re.IGNORECASE)


def _drop_body_talk(text):
    """Remove every sentence that comments on the user's body."""
    return _drop_sentences(text, BODY_TALK)


def _drop_sentences(text, pattern):
    """Remove each sentence (or list line) that matches: a regex, or a function that says
    whether a sentence goes. A line left with only markdown goes too."""
    bad = pattern.search if hasattr(pattern, "search") else pattern
    out = []
    for line in text.split("\n"):
        if not any(bad(s) for s in _SENTENCE.findall(line) if s):
            out.append(line)
            continue
        kept = "".join(s for s in _SENTENCE.findall(line) if not bad(s)).rstrip()
        if re.sub(r"[\s*_#>\-:]", "", kept):  # something besides markdown is left
            out.append(kept.lstrip() if not line[:1].isspace() else kept)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


# a list line that is only a link label, e.g. "- **Link:** View Listing", once the link is gone
LINK_ONLY_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:link|url)s?\s*(?:\*\*)?\s*:\s*(?:\*\*)?[\w ]{0,25}$",
                            re.IGNORECASE)


def _drop_fake_links(text, state):
    """The model only sees listing ids and titles, so any link it writes that isn't
    a real listing url is made up. Keep the link text, drop the link. A link that is
    only "View listing" or similar, or a "Link:" line, says nothing without it: drop it."""
    real = {l.get("url") for l in state["listings"].values()}

    def fix(m):
        if m.group(2) in real:
            return m.group(0)
        return "" if re.match(r"\s*(view|see|open|shop|buy|link)\b", m.group(1), re.IGNORECASE) else m.group(1)

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]*)\)", fix, text)
    text = re.sub(r"https?://[^\s)]+", lambda m: m.group(0) if m.group(0) in real else "", text)
    lines = [l for l in text.split("\n")
             if not (LINK_ONLY_LINE.match(l) and not any(u and u in l for u in real))]
    return "\n".join(l for l in lines if not re.fullmatch(r"\s*[-*]\s*(\*\*)?\s*(\*\*)?\s*", l))


def _fallback_reply(state):
    """The model sometimes ends with an empty answer. Never show the user a blank reply."""
    outfits = state["outfits"]
    if outfits:
        names = ", ".join(o.get("title") or f"Outfit {i}" for i, o in enumerate(outfits, 1))
        return f"Here's what I found for you: {names}. Each card shows the pieces, prices and links."
    if state["listings"]:
        return "I found a few listings but couldn't put outfits together. Could you tell me a bit more about what you want?"
    return "Sorry, I couldn't finish that one. Could you try asking again, maybe with a bit more detail?"


def _outfit_cards(state):
    """Build the cards from stored data, so prices and links are always the
    real ones from search and never something the model typed."""
    cards = []
    for o in state["outfits"]:
        listings = [state["listings"][i] for i in o.get("listing_ids", []) if i in state["listings"]]
        cards.append({
            "title": o.get("title", ""),
            "why": o.get("why", ""),
            "single": bool(o.get("single")),  # one item on its own: the card doesn't say "outfit"
            "closet_items": [state["closet_items"][i] for i in o.get("closet_item_ids", [])
                             if i in state["closet_items"]],
            "listings": listings,
            "total_price": round(sum(l["price"] for l in listings), 2),  # closet pieces are free
            "budget_max": state.get("budget_max"),
        })
    return cards
