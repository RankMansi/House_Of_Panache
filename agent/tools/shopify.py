"""Live product search through Shopify's Global Catalog MCP server.

No API key needed for search. Prices come back in minor units (2449 = $24.49).
We fetch at request time and never save results to disk.
"""
import os
import re

import requests

ENDPOINT = "https://catalog.shopify.com/api/ucp/mcp"
DEFAULT_PROFILE = "https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json"


class CatalogError(Exception):
    pass


def shopify_search(query, budget_max=None, limit=10, image_b64=None, image_type="image/jpeg", timeout=20):
    catalog = {
        "filters": {"condition": ["secondhand"]},  # has to be a list
        "context": {"address_country": "US", "currency": "USD"},
        "pagination": {"limit": limit},
    }
    if query:
        catalog["query"] = query
    if image_b64:
        catalog["like"] = [{"image": {"content_type": image_type, "data": image_b64}}]
    if budget_max is not None:
        catalog["filters"]["price"] = {"max": int(round(budget_max * 100))}

    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "search_catalog",
            "arguments": {
                "meta": {"ucp-agent": {"profile": os.getenv("SHOPIFY_AGENT_PROFILE", DEFAULT_PROFILE)}},
                "catalog": catalog,
            },
        },
    }
    try:
        resp = requests.post(
            ENDPOINT,
            json=body,
            headers={"Accept": "application/json, text/event-stream"},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as e:
        raise CatalogError(f"catalog request failed: {e}") from e

    if "error" in data:
        raise CatalogError(str(data["error"].get("message", data["error"])))
    result = data.get("result", {})
    if result.get("isError"):
        raise CatalogError("catalog returned an error")

    products = result.get("structuredContent", {}).get("products", [])
    return [listing for product in products for variant in product.get("variants") or []
            if (listing := _to_listing(product, variant))]


SHOE_OPTION = re.compile(r"\bshoe (?:size|fit|width)\b", re.IGNORECASE)


def _to_listing(product, variant=None):
    """Flatten one catalog variant and preserve its own price, size, and link."""
    v = variant if variant is not None else next(iter(product.get("variants") or []), None)
    if v is None:
        return None
    price = v.get("price") or {}
    if price.get("amount") is None:
        return None
    media = v.get("media") or product.get("media") or []
    seller = v.get("seller") or {}
    size = next((option["label"] for option in v.get("options") or []
                 if isinstance(option, dict) and str(option.get("name", "")).strip().lower() == "size"
                 and isinstance(option.get("label"), str) and option["label"].strip()), None)
    option_names = " ".join(str(o.get("name", "")) for o in [*(product.get("options") or []), *(v.get("options") or [])]
                            if isinstance(o, dict))
    return {
        "id": v.get("id") or product.get("id"),
        "title": product.get("title", ""),
        # most shoe titles don't say what they are ("Glycerin 23", "Ghost 17"), but the size
        # option does ("Numeric shoe size", "Shoe fit"). used only when the title says nothing
        "category_hint": "shoes" if SHOE_OPTION.search(option_names) else None,
        "product_id": product.get("id"),
        "size": size,
        "price": price["amount"] / 100,
        "currency": price.get("currency"),
        "image_url": media[0].get("url") if media else None,
        "url": v.get("url"),
        "seller": seller.get("name"),
        "condition": v.get("condition") or [],
        "available": (v.get("availability") or {}).get("available", True),
        "source": "shopify",
    }
