"""Break things on purpose for one case, so the evals can see how the agent copes.

A case can set "faults" (all optional):
  catalog: "down"            every catalog search fails (backup data path)
           "flaky"           the first catalog search fails, the rest work (the retry)
           "empty"           every search finds nothing
  replace_listings: [listing] every search returns exactly these (malformed data on purpose)
  plant_listings: [listing]   put these in front of every search's results (prompt injection
                              in store data, e.g. instructions in a listing title)
  model: ["unknown_tool"]     the model's first step calls a tool that doesn't exist
         ["bad_args"]         the model's first tool call has unreadable JSON arguments
         ["empty_answer"]     the model's final answer is empty

Faults wrap whatever is underneath, so they work with the real model and catalog,
with --fake, and on top of --offline.
"""
from contextlib import contextmanager

from agent.llm import LLMReply, ToolCall
from agent.tools import search
from agent.tools.shopify import CatalogError

BAD_JSON = '{"query": "black ank'


@contextmanager
def catalog_faults(case):
    faults = case.get("faults") or {}
    mode = faults.get("catalog")
    replace = faults.get("replace_listings")
    plant = faults.get("plant_listings") or []
    if not (mode or replace is not None or plant):
        yield
        return

    real = search.shopify_search
    calls = {"n": 0}

    def faulty(query, budget_max=None, limit=10, **kwargs):
        calls["n"] += 1
        if mode == "down" or (mode == "flaky" and calls["n"] == 1):
            raise CatalogError(f"catalog fault injected by the eval ({mode})")
        if mode == "empty":
            return []
        found = [dict(l) for l in replace] if replace is not None else \
            real(query, budget_max=budget_max, limit=limit, **kwargs)
        return [dict(l) for l in plant] + found

    search.shopify_search = faulty
    try:
        yield
    finally:
        search.shopify_search = real


class FaultyLLM:
    """Wraps a model and spoils some of its answers, as named in the case's faults."""

    def __init__(self, inner, faults):
        self.inner, self.faults, self.done = inner, set(faults), set()

    def _once(self, name):
        if name in self.faults and name not in self.done:
            self.done.add(name)
            return True
        return False

    def complete(self, messages, tools):
        if tools and self._once("unknown_tool"):
            return LLMReply(tool_calls=[ToolCall("call_fault_unknown", "check_store_inventory",
                                                 {"item": "jacket"})])
        reply = self.inner.complete(messages, tools)
        if reply.tool_calls and self._once("bad_args"):
            first = reply.tool_calls[0]
            reply.tool_calls[0] = ToolCall(first.id, first.name, {"_bad_json": BAD_JSON})
        if not reply.tool_calls and "empty_answer" in self.faults:
            reply = LLMReply(content="")
        return reply


def wrap_llm(llm, case):
    model_faults = (case.get("faults") or {}).get("model")
    return FaultyLLM(llm, model_faults) if model_faults else llm
