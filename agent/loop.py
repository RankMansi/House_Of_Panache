"""The agent loop: ask the model what to do, run the tools it picks, feed the
results back, repeat until it answers or hits the tool call limit."""
import json
import os
import re
import time

from . import store
from .llm import ToolCall
from .prompts import SYSTEM_PROMPT, WRAP_UP_PROMPT
from .tools import PROGRESS_LABELS, TOOL_SCHEMAS, TOOLS
from .tools.search import asks_budget, conversation_budget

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

    while True:
        reply = llm.complete(messages, TOOL_SCHEMAS)
        lap += 1
        if not reply.tool_calls:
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
        "reply": _say_if_placeholder(_drop_fake_links(reply.content or "", state), state),
        "outfits": _outfit_cards(state),
        "listings": list(state["listings"].values()),
        "search_source": state["search_source"],
        "trace": trace,
        "hit_tool_limit": hit_limit,
    }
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


def _drop_fake_links(text, state):
    """The model only sees listing ids and titles, so any link it writes that isn't
    a real listing url is made up. Keep the link text, drop the link."""
    real = {l.get("url") for l in state["listings"].values()}

    def fix(m):
        return m.group(0) if m.group(2) in real else m.group(1)

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", fix, text)
    return re.sub(r"https?://[^\s)]+", lambda m: m.group(0) if m.group(0) in real else "", text)


def _outfit_cards(state):
    """Build the cards from stored data, so prices and links are always the
    real ones from search and never something the model typed."""
    cards = []
    for o in state["outfits"]:
        listings = [state["listings"][i] for i in o.get("listing_ids", []) if i in state["listings"]]
        cards.append({
            "title": o.get("title", ""),
            "why": o.get("why", ""),
            "closet_items": [state["closet_items"][i] for i in o.get("closet_item_ids", [])
                             if i in state["closet_items"]],
            "listings": listings,
            "total_price": round(sum(l["price"] for l in listings), 2),  # closet pieces are free
            "budget_max": state.get("budget_max"),
        })
    return cards
