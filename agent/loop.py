"""The agent loop: ask the model what to do, run the tools it picks, feed the
results back, repeat until it answers or hits the tool call limit."""
import json
import re

from .llm import ToolCall
from .prompts import SYSTEM_PROMPT, WRAP_UP_PROMPT
from .tools import PROGRESS_LABELS, TOOL_SCHEMAS, TOOLS
from .tools.search import conversation_budget

MAX_TOOL_CALLS = 10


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
        "feedback": [],
    }


def run_agent(user_message, user_id, llm, history=None, uploads=None, on_progress=None,
              tools=None, max_tool_calls=MAX_TOOL_CALLS, preferences=None):
    """Run one user request.

    history:     earlier chat messages in OpenAI format (role/content), optional
    uploads:     {image_id: base64 string} for photos uploaded with this message
    on_progress: callback(event dict) so the frontend can show what's happening
    preferences: {"budget_max": 50, "size": "S"} from the form next to the chat, optional
    Returns a dict with the reply text, outfit cards, and a trace of tool calls.
    """
    tools = tools or TOOLS
    emit = on_progress or (lambda event: None)
    ctx = {"user_id": user_id, "uploads": uploads or {}, "state": new_state(),
           "preferences": preferences or {}, "shopping_request": user_message,
           "shopping_history": [m["content"] for m in (history or []) if m["role"] == "user"],
           # asked once already? then search with whatever answer the user gave
           "asked_budget": any("budget" in (m.get("content") or "").lower()
                               for m in (history or []) if m["role"] == "assistant")}
    # this conversation's budget: the form, else what the user said in the chat. a budget
    # saved from an earlier conversation never applies on its own
    if ctx["preferences"].get("budget_max") is not None:
        ctx["state"]["budget_max"] = float(ctx["preferences"]["budget_max"])
    else:
        ctx["state"]["budget_max"] = conversation_budget(
            [*(history or []), {"role": "user", "content": user_message}])


    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history or []
    if uploads:
        user_message += f"\n\n(uploaded image ids: {', '.join(uploads)})"
    messages.append({"role": "user", "content": user_message})

    trace, calls_made, hit_limit = [], 0, False

    # always load memory first ourselves. the model sometimes skips it, and then
    # the outfits come back with nothing from the user's closet
    first = ToolCall(id="call_memory", name="retrieve_memory", args={"query": user_message})
    result = _run_tool(first, tools, ctx, emit)
    calls_made += 1
    trace.append({"tool": first.name, "args": first.args, "ok": "error" not in result})
    messages.append({"role": "assistant", "content": None, "tool_calls": [
        {"id": first.id, "type": "function",
         "function": {"name": first.name, "arguments": json.dumps(first.args)}}]})
    messages.append({"role": "tool", "tool_call_id": first.id, "content": json.dumps(result)})

    while True:
        reply = llm.complete(messages, TOOL_SCHEMAS)
        if not reply.tool_calls:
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

        for tc in reply.tool_calls:
            if calls_made >= max_tool_calls:
                hit_limit = True
                result = {"error": "tool call limit reached, answer with what you have"}
            else:
                calls_made += 1
                result = _run_tool(tc, tools, ctx, emit)
            trace.append({"tool": tc.name, "args": tc.args, "ok": "error" not in result})
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})

        if hit_limit:
            messages.append({"role": "system", "content": WRAP_UP_PROMPT})
            reply = llm.complete(messages, None)  # no tools, it has to answer
            break

    emit({"type": "done"})
    state = ctx["state"]
    return {
        "reply": _drop_fake_links(reply.content or "", state),
        "outfits": _outfit_cards(state),
        "listings": list(state["listings"].values()),
        "search_source": state["search_source"],
        "trace": trace,
        "hit_tool_limit": hit_limit,
    }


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
