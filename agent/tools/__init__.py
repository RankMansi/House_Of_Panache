"""Tool registry. The agent loop only knows about this dict.

Every tool is a function fn(args: dict, ctx: dict) -> dict.
To plug in a real implementation, import it here and replace the stub.
"""
from . import stubs
from .ranking import rank_products, recommend_outfits
from .schemas import PROGRESS_LABELS, TOOL_SCHEMAS
from .search import search_products

TOOLS = {
    "analyze_style": stubs.analyze_style,      # TODO real one (Hailey)
    "analyze_closet": stubs.analyze_closet,    # TODO real one (Hailey)
    "save_closet": stubs.save_closet,          # TODO real one (Hailey)
    "retrieve_memory": stubs.retrieve_memory,  # TODO real one (Hailey)
    "search_products": search_products,        # Shopify catalog + fallback
    "rank_products": rank_products,            # first version: style match, price, closet gap (Esha)
    "recommend_outfits": recommend_outfits,    # first version: closet pieces + top listings (Esha)
}

__all__ = ["TOOLS", "TOOL_SCHEMAS", "PROGRESS_LABELS"]
